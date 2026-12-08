"""Agent-to-Server Protocol v1 and fleet inventory endpoints."""

import hmac
import secrets
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status

from api.v1.auth import get_current_user
from app.core.config import settings
from app.core.database import DbSession
from app.core.security import hash_agent_token
from app.models.db import Agent, RecoveryAction, User
from app.models.protocol import (
    ActionResultRequest,
    ActionResultResponse,
    ActionType,
    AgentRegisterRequest,
    AgentRegisterResponse,
    HeartbeatRequest,
    HeartbeatResponse,
    PendingAction,
)
from app.models.schemas import AgentOut
from services.audit import record_audit
from services.incident_engine import sweep_offline_agents

router = APIRouter(prefix="/agents", tags=["agents"])


def _require_bootstrap_token(
    x_bootstrap_token: Annotated[str | None, Header()] = None,
) -> None:
    if not x_bootstrap_token or not hmac.compare_digest(
        x_bootstrap_token, settings.bootstrap_token
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing bootstrap token",
        )


def _require_agent_auth(
    db: DbSession,
    authorization: Annotated[str | None, Header()] = None,
    x_agent_id: Annotated[str | None, Header()] = None,
) -> Agent:
    if not authorization or not authorization.startswith("Bearer ") or not x_agent_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing agent credentials",
        )
    token = authorization.removeprefix("Bearer ").strip()
    agent = db.get(Agent, x_agent_id)
    if agent is None or not hmac.compare_digest(agent.token_hash, hash_agent_token(token)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid agent credentials",
        )
    return agent


@router.get("", response_model=list[AgentOut])
def list_agents(
    _user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
) -> list[AgentOut]:
    """List all registered servers after sweeping for offline agents."""
    sweep_offline_agents(db)
    agents = db.query(Agent).order_by(Agent.registered_at.desc()).all()
    return [
        AgentOut(
            id=a.id,
            hostname=a.hostname,
            ip_address=a.ip_address,
            os=a.os,
            arch=a.arch,
            agent_version=a.agent_version,
            status=a.status,
            registered_at=a.registered_at,
            last_heartbeat_at=a.last_heartbeat_at,
            last_metrics=a.last_metrics,
            last_services=a.last_services or [],
        )
        for a in agents
    ]


@router.post(
    "/register",
    response_model=AgentRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_require_bootstrap_token)],
)
def register_agent(
    payload: AgentRegisterRequest,
    db: DbSession,
) -> AgentRegisterResponse:
    """Register a monitored host and issue a scoped agent bearer token."""
    agent_id = str(uuid.uuid4())
    raw_token = f"sops_live_{secrets.token_urlsafe(32)}"
    agent = Agent(
        id=agent_id,
        token_hash=hash_agent_token(raw_token),
        hostname=payload.hostname,
        ip_address=payload.ip_address,
        os=payload.os,
        arch=payload.arch,
        agent_version=payload.agent_version,
        capabilities=list(payload.capabilities),
        status="online",
    )
    db.add(agent)
    record_audit(
        db,
        actor=f"agent:{payload.hostname}",
        action="register_agent",
        resource_type="agent",
        resource_id=agent_id,
        details=f"ip={payload.ip_address} os={payload.os}/{payload.arch}",
    )
    db.commit()

    return AgentRegisterResponse(
        agent_id=agent_id,
        agent_token=raw_token,
        heartbeat_interval_seconds=settings.heartbeat_interval_seconds,
        allowed_actions=list(ActionType),
    )


@router.post("/heartbeat", response_model=HeartbeatResponse)
def agent_heartbeat(
    payload: HeartbeatRequest,
    agent: Annotated[Agent, Depends(_require_agent_auth)],
    db: DbSession,
) -> HeartbeatResponse:
    """Accept a periodic agent heartbeat and return any queued recovery actions."""
    if payload.agent_id != agent.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent ID mismatch",
        )
    agent.status = "online"
    agent.last_heartbeat_at = datetime.now(UTC)
    agent.last_metrics = payload.metrics.model_dump()
    agent.last_services = [svc.model_dump() for svc in payload.services]

    pending_rows = (
        db.query(RecoveryAction)
        .filter(RecoveryAction.agent_id == agent.id, RecoveryAction.status == "pending")
        .order_by(RecoveryAction.issued_at.asc())
        .all()
    )
    pending_actions: list[PendingAction] = []
    for row in pending_rows:
        row.status = "dispatched"
        pending_actions.append(
            PendingAction(
                action_id=row.id,
                action_type=ActionType(row.action_type),
                target=row.target,
                timeout_seconds=row.timeout_seconds,
                issued_at=row.issued_at,
            )
        )
    db.commit()

    return HeartbeatResponse(
        status="ok",
        server_time=datetime.now(UTC),
        pending_actions=pending_actions,
    )


@router.post("/{agent_id}/actions/{action_id}/result", response_model=ActionResultResponse)
def report_action_result(
    agent_id: str,
    action_id: str,
    payload: ActionResultRequest,
    agent: Annotated[Agent, Depends(_require_agent_auth)],
    db: DbSession,
) -> ActionResultResponse:
    """Record the outcome of an allowlisted recovery action executed by an agent."""
    if agent_id != agent.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent ID mismatch",
        )
    action = (
        db.query(RecoveryAction)
        .filter(RecoveryAction.id == action_id, RecoveryAction.agent_id == agent.id)
        .first()
    )
    if action is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery action not found",
        )
    action.status = payload.status.value
    action.exit_code = payload.exit_code
    action.message = payload.message
    action.executed_at = payload.executed_at
    action.duration_ms = payload.duration_ms

    record_audit(
        db,
        actor=f"agent:{agent.hostname}",
        action="recovery_action_result",
        resource_type="recovery_action",
        resource_id=action.id,
        details=f"status={payload.status.value} exit_code={payload.exit_code}",
    )
    db.commit()
    return ActionResultResponse(recorded=True, action_id=action_id)
