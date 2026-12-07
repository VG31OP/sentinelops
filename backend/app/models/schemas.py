"""API request/response Pydantic schemas for dashboard, alerts, policies, and deployments."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.protocol import ActionType, SafeTargetStr


class UserRegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    role: Literal["admin", "operator", "viewer"] = "viewer"


class UserLoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    email: str


class UserOut(BaseModel):
    id: str
    email: str
    role: str
    created_at: datetime


class AgentOut(BaseModel):
    id: str
    hostname: str
    ip_address: str
    os: str
    arch: str
    agent_version: str
    status: str
    registered_at: datetime
    last_heartbeat_at: datetime | None
    last_metrics: dict | None
    last_services: list


class AlertmanagerAlert(BaseModel):
    status: Literal["firing", "resolved"]
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    fingerprint: str = ""


class AlertmanagerWebhookPayload(BaseModel):
    status: Literal["firing", "resolved"] = "firing"
    alerts: list[AlertmanagerAlert] = Field(default_factory=list)


class IncidentOut(BaseModel):
    id: str
    agent_id: str | None
    fingerprint: str
    alert_name: str
    title: str
    severity: str
    status: str
    details: str
    started_at: datetime
    resolved_at: datetime | None


class RecoveryPolicyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=128)
    alert_name: str = Field(..., min_length=2, max_length=128)
    action_type: ActionType
    target: SafeTargetStr
    cooldown_seconds: int = Field(default=300, ge=30, le=86400)


class RecoveryPolicyOut(BaseModel):
    id: str
    name: str
    alert_name: str
    action_type: str
    target: str
    enabled: bool
    cooldown_seconds: int
    created_at: datetime


class ManualActionRequest(BaseModel):
    agent_id: str
    action_type: ActionType
    target: SafeTargetStr
    timeout_seconds: int = Field(default=30, ge=5, le=300)


class RecoveryActionOut(BaseModel):
    id: str
    agent_id: str
    incident_id: str | None
    action_type: str
    target: str
    status: str
    exit_code: int | None
    message: str
    issued_at: datetime
    executed_at: datetime | None
    duration_ms: int | None


class AuditLogOut(BaseModel):
    id: str
    actor: str
    action: str
    resource_type: str
    resource_id: str
    details: str
    created_at: datetime


class DeploymentCreate(BaseModel):
    service: str = Field(..., min_length=1, max_length=128)
    version: str = Field(..., min_length=1, max_length=64)
    environment: str = "production"
    status: Literal["succeeded", "failed"] = "succeeded"
    commit_sha: str = ""
    triggered_by: str = "github-actions"


class DeploymentOut(BaseModel):
    id: str
    service: str
    version: str
    environment: str
    status: str
    commit_sha: str
    triggered_by: str
    created_at: datetime
