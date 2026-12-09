"""Control Plane endpoints: alerts, incidents, recovery policies, actions, audit logs, deployments."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from api.v1.auth import get_current_user, require_roles
from app.core.database import DbSession
from app.models.db import (
    Agent,
    AuditLog,
    DeploymentEvent,
    Incident,
    RecoveryAction,
    RecoveryPolicy,
    User,
)
from app.models.schemas import (
    AlertmanagerWebhookPayload,
    AuditLogOut,
    DeploymentCreate,
    DeploymentOut,
    IncidentOut,
    ManualActionRequest,
    RecoveryActionOut,
    RecoveryPolicyCreate,
    RecoveryPolicyOut,
)
from services.audit import record_audit
from services.incident_engine import process_alertmanager_webhook, sweep_offline_agents

router = APIRouter(tags=["control-plane"])


@router.get("/overview")
def get_overview(
    _user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
) -> dict[str, int]:
    """Return high-level fleet, incident, and recovery counters for the dashboard."""
    sweep_offline_agents(db)
    return {
        "total_agents": db.query(Agent).count(),
        "online_agents": db.query(Agent).filter(Agent.status == "online").count(),
        "offline_agents": db.query(Agent).filter(Agent.status == "offline").count(),
        "active_incidents": db.query(Incident).filter(Incident.status != "resolved").count(),
        "total_recoveries": db.query(RecoveryAction).count(),
        "successful_recoveries": db.query(RecoveryAction)
        .filter(RecoveryAction.status == "succeeded")
        .count(),
    }


@router.post("/alerts/webhook")
def receive_alertmanager_webhook(
    payload: AlertmanagerWebhookPayload,
    db: DbSession,
) -> dict[str, int]:
    """Ingest Alertmanager firing/resolved webhooks into incidents and recovery workflows."""
    return process_alertmanager_webhook(db, payload)


@router.get("/incidents", response_model=list[IncidentOut])
def list_incidents(
    _user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
) -> list[IncidentOut]:
    """List incidents ordered by most recent first."""
    rows = db.query(Incident).order_by(Incident.started_at.desc()).limit(100).all()
    return [
        IncidentOut(
            id=r.id,
            agent_id=r.agent_id,
            fingerprint=r.fingerprint,
            alert_name=r.alert_name,
            title=r.title,
            severity=r.severity,
            status=r.status,
            details=r.details,
            started_at=r.started_at,
            resolved_at=r.resolved_at,
        )
        for r in rows
    ]


@router.post("/incidents/{incident_id}/acknowledge", response_model=IncidentOut)
def acknowledge_incident(
    incident_id: str,
    user: Annotated[User, Depends(require_roles("admin", "operator"))],
    db: DbSession,
) -> IncidentOut:
    """Acknowledge a firing incident."""
    row = db.get(Incident, incident_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    row.status = "acknowledged"
    record_audit(
        db,
        actor=user.email,
        action="acknowledge_incident",
        resource_type="incident",
        resource_id=row.id,
    )
    db.commit()
    db.refresh(row)
    return IncidentOut(
        id=row.id,
        agent_id=row.agent_id,
        fingerprint=row.fingerprint,
        alert_name=row.alert_name,
        title=row.title,
        severity=row.severity,
        status=row.status,
        details=row.details,
        started_at=row.started_at,
        resolved_at=row.resolved_at,
    )


@router.post("/incidents/{incident_id}/resolve", response_model=IncidentOut)
def resolve_incident(
    incident_id: str,
    user: Annotated[User, Depends(require_roles("admin", "operator"))],
    db: DbSession,
) -> IncidentOut:
    """Manually resolve an incident."""
    row = db.get(Incident, incident_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    row.status = "resolved"
    row.resolved_at = datetime.now(UTC)
    record_audit(
        db,
        actor=user.email,
        action="resolve_incident",
        resource_type="incident",
        resource_id=row.id,
    )
    db.commit()
    db.refresh(row)
    return IncidentOut(
        id=row.id,
        agent_id=row.agent_id,
        fingerprint=row.fingerprint,
        alert_name=row.alert_name,
        title=row.title,
        severity=row.severity,
        status=row.status,
        details=row.details,
        started_at=row.started_at,
        resolved_at=row.resolved_at,
    )


@router.get("/policies", response_model=list[RecoveryPolicyOut])
def list_policies(
    _user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
) -> list[RecoveryPolicyOut]:
    """List automated allowlisted recovery policies."""
    rows = db.query(RecoveryPolicy).order_by(RecoveryPolicy.created_at.desc()).all()
    return [
        RecoveryPolicyOut(
            id=r.id,
            name=r.name,
            alert_name=r.alert_name,
            action_type=r.action_type,
            target=r.target,
            enabled=r.enabled,
            cooldown_seconds=r.cooldown_seconds,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/policies", response_model=RecoveryPolicyOut, status_code=status.HTTP_201_CREATED)
def create_policy(
    payload: RecoveryPolicyCreate,
    user: Annotated[User, Depends(require_roles("admin"))],
    db: DbSession,
) -> RecoveryPolicyOut:
    """Create a new automated recovery policy (admin only)."""
    policy = RecoveryPolicy(
        id=f"pol_{uuid.uuid4().hex[:12]}",
        name=payload.name,
        alert_name=payload.alert_name,
        action_type=payload.action_type.value,
        target=payload.target,
        cooldown_seconds=payload.cooldown_seconds,
    )
    db.add(policy)
    record_audit(
        db,
        actor=user.email,
        action="create_policy",
        resource_type="recovery_policy",
        resource_id=policy.id,
        details=f"alert={payload.alert_name} action={payload.action_type.value}:{payload.target}",
    )
    db.commit()
    db.refresh(policy)
    return RecoveryPolicyOut(
        id=policy.id,
        name=policy.name,
        alert_name=policy.alert_name,
        action_type=policy.action_type,
        target=policy.target,
        enabled=policy.enabled,
        cooldown_seconds=policy.cooldown_seconds,
        created_at=policy.created_at,
    )


@router.get("/actions", response_model=list[RecoveryActionOut])
def list_actions(
    _user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
) -> list[RecoveryActionOut]:
    """List queued and executed recovery actions."""
    rows = db.query(RecoveryAction).order_by(RecoveryAction.issued_at.desc()).limit(100).all()
    return [
        RecoveryActionOut(
            id=r.id,
            agent_id=r.agent_id,
            incident_id=r.incident_id,
            action_type=r.action_type,
            target=r.target,
            status=r.status,
            exit_code=r.exit_code,
            message=r.message,
            issued_at=r.issued_at,
            executed_at=r.executed_at,
            duration_ms=r.duration_ms,
        )
        for r in rows
    ]


@router.post("/actions", response_model=RecoveryActionOut, status_code=status.HTTP_201_CREATED)
def queue_manual_action(
    payload: ManualActionRequest,
    user: Annotated[User, Depends(require_roles("admin", "operator"))],
    db: DbSession,
) -> RecoveryActionOut:
    """Queue an allowlisted recovery action for an agent (operator/admin only)."""
    agent = db.get(Agent, payload.agent_id)
    if agent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    action = RecoveryAction(
        id=f"act_{uuid.uuid4().hex[:12]}",
        agent_id=payload.agent_id,
        action_type=payload.action_type.value,
        target=payload.target,
        timeout_seconds=payload.timeout_seconds,
        status="pending",
    )
    db.add(action)
    record_audit(
        db,
        actor=user.email,
        action="queue_manual_action",
        resource_type="recovery_action",
        resource_id=action.id,
        details=f"agent={agent.hostname} action={payload.action_type.value}:{payload.target}",
    )
    db.commit()
    db.refresh(action)
    return RecoveryActionOut(
        id=action.id,
        agent_id=action.agent_id,
        incident_id=action.incident_id,
        action_type=action.action_type,
        target=action.target,
        status=action.status,
        exit_code=action.exit_code,
        message=action.message,
        issued_at=action.issued_at,
        executed_at=action.executed_at,
        duration_ms=action.duration_ms,
    )


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    _user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
) -> list[AuditLogOut]:
    """List immutable operational audit logs."""
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(100).all()
    return [
        AuditLogOut(
            id=r.id,
            actor=r.actor,
            action=r.action,
            resource_type=r.resource_type,
            resource_id=r.resource_id,
            details=r.details,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/deployments", response_model=list[DeploymentOut])
def list_deployments(
    _user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
) -> list[DeploymentOut]:
    """List CI/CD deployment events."""
    rows = db.query(DeploymentEvent).order_by(DeploymentEvent.created_at.desc()).limit(50).all()
    return [
        DeploymentOut(
            id=r.id,
            service=r.service,
            version=r.version,
            environment=r.environment,
            status=r.status,
            commit_sha=r.commit_sha,
            triggered_by=r.triggered_by,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/deployments", response_model=DeploymentOut, status_code=status.HTTP_201_CREATED)
def record_deployment(
    payload: DeploymentCreate,
    user: Annotated[User, Depends(require_roles("admin", "operator"))],
    db: DbSession,
) -> DeploymentOut:
    """Record a CI/CD deployment event and raise an incident if deployment failed."""
    dep = DeploymentEvent(
        id=f"dep_{uuid.uuid4().hex[:12]}",
        service=payload.service,
        version=payload.version,
        environment=payload.environment,
        status=payload.status,
        commit_sha=payload.commit_sha,
        triggered_by=payload.triggered_by,
    )
    db.add(dep)
    if payload.status == "failed":
        inc = Incident(
            id=f"inc_{uuid.uuid4().hex[:12]}",
            fingerprint=f"DeploymentFailed:{payload.service}:{payload.version}",
            alert_name="DeploymentFailed",
            title=f"Deployment failed: {payload.service} {payload.version}",
            severity="critical",
            status="firing",
            details=f"env={payload.environment} commit={payload.commit_sha}",
        )
        db.add(inc)
    record_audit(
        db,
        actor=user.email,
        action="record_deployment",
        resource_type="deployment",
        resource_id=dep.id,
        details=f"{payload.service}@{payload.version} status={payload.status}",
    )
    db.commit()
    db.refresh(dep)
    return DeploymentOut(
        id=dep.id,
        service=dep.service,
        version=dep.version,
        environment=dep.environment,
        status=dep.status,
        commit_sha=dep.commit_sha,
        triggered_by=dep.triggered_by,
        created_at=dep.created_at,
    )
