"""Tests for SentinelOps Control Plane health and Agent-to-Server Protocol v1."""

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.models.db import RecoveryAction

client = TestClient(app)


def _register_sample_agent() -> tuple[str, str]:
    resp = client.post(
        "/api/v1/agents/register",
        headers={"X-Bootstrap-Token": settings.bootstrap_token},
        json={
            "hostname": "prod-web-01",
            "ip_address": "10.0.1.15",
            "os": "linux",
            "arch": "amd64",
            "agent_version": "1.0.0",
            "capabilities": ["metrics", "systemd_restart"],
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["agent_id"], data["agent_token"]


def test_health_endpoint() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_register_rejects_invalid_bootstrap_token() -> None:
    resp = client.post(
        "/api/v1/agents/register",
        headers={"X-Bootstrap-Token": "wrong-token"},
        json={
            "hostname": "prod-web-01",
            "ip_address": "10.0.1.15",
            "os": "linux",
            "arch": "amd64",
            "agent_version": "1.0.0",
        },
    )
    assert resp.status_code == 401


def test_heartbeat_and_allowlisted_action_delivery() -> None:
    agent_id, token = _register_sample_agent()

    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        action_id = f"act_{uuid.uuid4().hex[:8]}"
        db.add(
            RecoveryAction(
                id=action_id,
                agent_id=agent_id,
                action_type="restart_service",
                target="nginx",
                timeout_seconds=30,
                status="pending",
            )
        )
        db.commit()
    finally:
        db.close()

    hb_resp = client.post(
        "/api/v1/agents/heartbeat",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Agent-ID": agent_id,
        },
        json={
            "agent_id": agent_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "uptime_seconds": 3600,
            "metrics": {
                "cpu_percent": 12.5,
                "memory_percent": 44.0,
                "disk_percent": 25.0,
                "load_1m": 0.25,
            },
            "services": [{"name": "nginx", "status": "failed", "healthy": False}],
        },
    )
    assert hb_resp.status_code == 200
    body = hb_resp.json()
    assert len(body["pending_actions"]) == 1
    assert body["pending_actions"][0]["action_id"] == action_id
    assert body["pending_actions"][0]["action_type"] == "restart_service"

    result_resp = client.post(
        f"/api/v1/agents/{agent_id}/actions/{action_id}/result",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Agent-ID": agent_id,
        },
        json={
            "status": "succeeded",
            "exit_code": 0,
            "message": "nginx restarted cleanly",
            "executed_at": datetime.now(UTC).isoformat(),
            "duration_ms": 850,
        },
    )
    assert result_resp.status_code == 200
    assert result_resp.json() == {"recorded": True, "action_id": action_id}


def test_rejects_unsafe_service_target() -> None:
    agent_id, token = _register_sample_agent()
    resp = client.post(
        "/api/v1/agents/heartbeat",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Agent-ID": agent_id,
        },
        json={
            "agent_id": agent_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "uptime_seconds": 100,
            "metrics": {
                "cpu_percent": 5.0,
                "memory_percent": 20.0,
                "disk_percent": 10.0,
                "load_1m": 0.1,
            },
            "services": [{"name": "nginx; rm -rf /", "status": "active", "healthy": True}],
        },
    )
    assert resp.status_code == 422
