"""End-to-end tests for Auth/RBAC, Alertmanager webhooks, recovery policies, and deployments."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import SessionLocal
from app.main import app
from app.models.db import Agent

client = TestClient(app)


def _auth_header(email: str, password: str, role: str = "viewer") -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "role": role},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_auth_rbac_and_end_to_end_incident_recovery() -> None:
    admin_hdr = _auth_header("admin@sentinelops.local", "StrongPass123!")
    viewer_hdr = _auth_header("viewer@sentinelops.local", "StrongPass123!", role="viewer")

    # Register an agent
    reg_agent = client.post(
        "/api/v1/agents/register",
        headers={"X-Bootstrap-Token": settings.bootstrap_token},
        json={
            "hostname": "app-01",
            "ip_address": "10.0.2.10",
            "os": "linux",
            "arch": "amd64",
            "agent_version": "1.0.0",
        },
    )
    assert reg_agent.status_code == 201
    agent_id = reg_agent.json()["agent_id"]
    agent_token = reg_agent.json()["agent_token"]

    # Viewer cannot create recovery policy
    denied = client.post(
        "/api/v1/policies",
        headers=viewer_hdr,
        json={
            "name": "Restart Nginx",
            "alert_name": "NginxDown",
            "action_type": "restart_service",
            "target": "nginx",
        },
    )
    assert denied.status_code == 403

    # Admin creates recovery policy
    pol = client.post(
        "/api/v1/policies",
        headers=admin_hdr,
        json={
            "name": "Restart Nginx",
            "alert_name": "NginxDown",
            "action_type": "restart_service",
            "target": "nginx",
            "cooldown_seconds": 120,
        },
    )
    assert pol.status_code == 201

    # Alertmanager fires NginxDown
    wh = client.post(
        "/api/v1/alerts/webhook",
        json={
            "status": "firing",
            "alerts": [
                {
                    "status": "firing",
                    "fingerprint": "fp-nginx-1",
                    "labels": {"alertname": "NginxDown", "severity": "critical", "host": "app-01"},
                    "annotations": {"summary": "Nginx is down on app-01"},
                }
            ],
        },
    )
    assert wh.status_code == 200
    assert wh.json() == {"created": 1, "resolved": 0, "queued_actions": 1}

    # Agent receives queued recovery action on heartbeat
    hb = client.post(
        "/api/v1/agents/heartbeat",
        headers={"Authorization": f"Bearer {agent_token}", "X-Agent-ID": agent_id},
        json={
            "agent_id": agent_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "uptime_seconds": 1200,
            "metrics": {
                "cpu_percent": 15.0,
                "memory_percent": 40.0,
                "disk_percent": 22.0,
                "load_1m": 0.3,
            },
        },
    )
    assert hb.status_code == 200
    actions = hb.json()["pending_actions"]
    assert len(actions) == 1
    assert actions[0]["target"] == "nginx"

    # Alertmanager resolves alert
    wh_res = client.post(
        "/api/v1/alerts/webhook",
        json={
            "status": "resolved",
            "alerts": [
                {
                    "status": "resolved",
                    "fingerprint": "fp-nginx-1",
                    "labels": {"alertname": "NginxDown", "severity": "critical", "host": "app-01"},
                }
            ],
        },
    )
    assert wh_res.status_code == 200
    assert wh_res.json()["resolved"] == 1

    # Audit logs and overview reflect activity
    audits = client.get("/api/v1/audit-logs", headers=admin_hdr)
    assert audits.status_code == 200
    assert len(audits.json()) >= 4


def test_failed_deployment_creates_incident_and_offline_sweep() -> None:
    admin_hdr = _auth_header("ops@sentinelops.local", "StrongPass123!")

    dep = client.post(
        "/api/v1/deployments",
        headers=admin_hdr,
        json={
            "service": "payments-api",
            "version": "v2.4.1",
            "environment": "production",
            "status": "failed",
            "commit_sha": "abc1234",
        },
    )
    assert dep.status_code == 201

    incidents = client.get("/api/v1/incidents", headers=admin_hdr)
    assert incidents.status_code == 200
    assert any(i["alert_name"] == "DeploymentFailed" for i in incidents.json())

    # Register agent and backdate heartbeat to trigger offline detection
    reg = client.post(
        "/api/v1/agents/register",
        headers={"X-Bootstrap-Token": settings.bootstrap_token},
        json={
            "hostname": "stale-node",
            "ip_address": "10.0.2.99",
            "os": "linux",
            "arch": "amd64",
            "agent_version": "1.0.0",
        },
    )
    agent_id = reg.json()["agent_id"]

    db = SessionLocal()
    try:
        row = db.get(Agent, agent_id)
        assert row is not None
        row.registered_at = datetime.now(UTC) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    agents_resp = client.get("/api/v1/agents", headers=admin_hdr)
    assert agents_resp.status_code == 200
    stale = next(a for a in agents_resp.json() if a["id"] == agent_id)
    assert stale["status"] == "offline"
