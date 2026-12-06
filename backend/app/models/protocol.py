"""Pydantic schemas for the SentinelOps Agent-to-Server Protocol v1."""

from datetime import UTC, datetime
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

SafeTargetStr = Annotated[
    str,
    StringConstraints(pattern=r"^[a-zA-Z0-9._@-]+$", min_length=1, max_length=128),
]


class ActionType(str, Enum):
    """Strictly allowlisted recovery action types (no arbitrary shell execution)."""

    RESTART_SERVICE = "restart_service"
    RELOAD_SERVICE = "reload_service"
    CLEAR_TMP_CACHE = "clear_tmp_cache"


class ActionOutcomeStatus(str, Enum):
    """Allowed execution result statuses reported by an agent."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REJECTED = "rejected"


class AgentRegisterRequest(BaseModel):
    """Payload sent by an agent during initial registration."""

    hostname: str = Field(..., min_length=1, max_length=255)
    ip_address: str = Field(..., min_length=1, max_length=64)
    os: str = Field(..., min_length=1, max_length=32)
    arch: str = Field(..., min_length=1, max_length=32)
    agent_version: str = Field(..., min_length=1, max_length=32)
    capabilities: list[str] = Field(default_factory=list)


class AgentRegisterResponse(BaseModel):
    """Credentials and configuration returned upon successful registration."""

    agent_id: str
    agent_token: str
    heartbeat_interval_seconds: int
    allowed_actions: list[ActionType]


class HostMetricsSummary(BaseModel):
    """Summary host metrics included in periodic agent heartbeats."""

    cpu_percent: float = Field(..., ge=0.0, le=100.0)
    memory_percent: float = Field(..., ge=0.0, le=100.0)
    disk_percent: float = Field(..., ge=0.0, le=100.0)
    load_1m: float = Field(..., ge=0.0)


class ServiceHealthItem(BaseModel):
    """Health status of a monitored service on the host."""

    name: SafeTargetStr
    status: str = Field(..., min_length=1, max_length=32)
    healthy: bool


class HeartbeatRequest(BaseModel):
    """Periodic heartbeat payload sent by a registered agent."""

    agent_id: str = Field(..., min_length=1, max_length=64)
    timestamp: datetime
    uptime_seconds: int = Field(..., ge=0)
    metrics: HostMetricsSummary
    services: list[ServiceHealthItem] = Field(default_factory=list)


class PendingAction(BaseModel):
    """Allowlisted recovery action queued for execution by the agent."""

    action_id: str
    action_type: ActionType
    target: SafeTargetStr
    timeout_seconds: int = Field(default=30, ge=5, le=300)
    issued_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class HeartbeatResponse(BaseModel):
    """Control Plane acknowledgement and any pending recovery actions."""

    status: str = "ok"
    server_time: datetime
    pending_actions: list[PendingAction] = Field(default_factory=list)


class ActionResultRequest(BaseModel):
    """Execution outcome reported by the agent for a queued recovery action."""

    status: ActionOutcomeStatus
    exit_code: int
    message: str = Field(..., max_length=1024)
    executed_at: datetime
    duration_ms: int = Field(..., ge=0)


class ActionResultResponse(BaseModel):
    """Acknowledgement that an action result was recorded."""

    recorded: bool
    action_id: str
