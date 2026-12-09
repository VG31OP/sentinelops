"""Incident detection, Alertmanager correlation, offline detection, and recovery queueing."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.db import Agent, Incident, RecoveryAction, RecoveryPolicy
from app.models.schemas import AlertmanagerWebhookPayload
from services.audit import record_audit
from services.notifier import send_alert_notification


def _find_agent_by_label(db: Session, labels: dict[str, str]) -> Agent | None:
    agent_id = labels.get("agent_id")
    if agent_id:
        return db.get(Agent, agent_id)
    hostname = labels.get("host") or labels.get("instance", "").split(":")[0]
    if hostname:
        return db.query(Agent).filter(Agent.hostname == hostname).first()
    return None


def _maybe_queue_policy_recovery(db: Session, incident: Incident) -> RecoveryAction | None:
    if not incident.agent_id:
        return None
    policy = (
        db.query(RecoveryPolicy)
        .filter(
            RecoveryPolicy.alert_name == incident.alert_name,
            RecoveryPolicy.enabled.is_(True),
        )
        .first()
    )
    if policy is None:
        return None

    cooldown_cutoff = datetime.now(UTC) - timedelta(seconds=policy.cooldown_seconds)
    recent = (
        db.query(RecoveryAction)
        .filter(
            RecoveryAction.agent_id == incident.agent_id,
            RecoveryAction.action_type == policy.action_type,
            RecoveryAction.target == policy.target,
            RecoveryAction.issued_at >= cooldown_cutoff,
        )
        .first()
    )
    if recent is not None:
        return None

    action = RecoveryAction(
        id=f"act_{uuid.uuid4().hex[:12]}",
        agent_id=incident.agent_id,
        incident_id=incident.id,
        action_type=policy.action_type,
        target=policy.target,
        status="pending",
    )
    db.add(action)
    record_audit(
        db,
        actor="policy-engine",
        action="queue_recovery_action",
        resource_type="recovery_action",
        resource_id=action.id,
        details=f"policy={policy.name} action={policy.action_type} target={policy.target}",
    )
    return action


def process_alertmanager_webhook(
    db: Session, payload: AlertmanagerWebhookPayload
) -> dict[str, int]:
    """Correlate Alertmanager alerts into incidents and trigger notifications/recovery."""
    created = 0
    resolved = 0
    queued_actions = 0

    for alert in payload.alerts:
        alert_name = alert.labels.get("alertname", "UnknownAlert")
        severity = alert.labels.get("severity", "warning")
        fingerprint = alert.fingerprint or f"{alert_name}:{alert.labels.get('instance', 'global')}"
        summary = alert.annotations.get("summary") or alert_name
        description = alert.annotations.get("description", "")

        existing = (
            db.query(Incident)
            .filter(Incident.fingerprint == fingerprint, Incident.status != "resolved")
            .first()
        )

        if alert.status == "firing":
            if existing is None:
                agent = _find_agent_by_label(db, alert.labels)
                incident = Incident(
                    id=f"inc_{uuid.uuid4().hex[:12]}",
                    agent_id=agent.id if agent else None,
                    fingerprint=fingerprint,
                    alert_name=alert_name,
                    title=summary,
                    severity=severity,
                    status="firing",
                    details=description,
                )
                db.add(incident)
                db.flush()
                created += 1
                record_audit(
                    db,
                    actor="alertmanager",
                    action="create_incident",
                    resource_type="incident",
                    resource_id=incident.id,
                    details=f"{alert_name} ({severity})",
                )
                send_alert_notification(summary, severity, "firing", description)
                if _maybe_queue_policy_recovery(db, incident) is not None:
                    queued_actions += 1
        elif alert.status == "resolved" and existing is not None:
            existing.status = "resolved"
            existing.resolved_at = datetime.now(UTC)
            resolved += 1
            record_audit(
                db,
                actor="alertmanager",
                action="resolve_incident",
                resource_type="incident",
                resource_id=existing.id,
                details=f"{alert_name} resolved",
            )
            send_alert_notification(existing.title, existing.severity, "resolved", "Alert cleared")

    db.commit()
    return {"created": created, "resolved": resolved, "queued_actions": queued_actions}


def sweep_offline_agents(db: Session) -> int:
    """Mark agents offline if their last heartbeat exceeds the offline threshold."""
    cutoff = datetime.now(UTC) - timedelta(seconds=settings.agent_offline_threshold_seconds)
    online_agents = db.query(Agent).filter(Agent.status == "online").all()
    marked_offline = 0

    for agent in online_agents:
        last_seen = agent.last_heartbeat_at or agent.registered_at
        if last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=UTC)
        if last_seen < cutoff:
            agent.status = "offline"
            marked_offline += 1
            fingerprint = f"AgentOffline:{agent.id}"
            existing = (
                db.query(Incident)
                .filter(Incident.fingerprint == fingerprint, Incident.status != "resolved")
                .first()
            )
            if existing is None:
                incident = Incident(
                    id=f"inc_{uuid.uuid4().hex[:12]}",
                    agent_id=agent.id,
                    fingerprint=fingerprint,
                    alert_name="AgentOffline",
                    title=f"Agent offline: {agent.hostname}",
                    severity="critical",
                    status="firing",
                    details=f"No heartbeat received since {last_seen.isoformat()}",
                )
                db.add(incident)
                record_audit(
                    db,
                    actor="watchdog",
                    action="agent_offline",
                    resource_type="agent",
                    resource_id=agent.id,
                    details=f"hostname={agent.hostname}",
                )
    if marked_offline:
        db.commit()
    return marked_offline
