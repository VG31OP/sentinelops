"""Operational audit log writer."""

import uuid

from sqlalchemy.orm import Session

from app.models.db import AuditLog


def record_audit(
    db: Session,
    *,
    actor: str,
    action: str,
    resource_type: str,
    resource_id: str,
    details: str = "",
) -> AuditLog:
    """Persist an immutable audit log entry."""
    entry = AuditLog(
        id=f"aud_{uuid.uuid4().hex[:12]}",
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
    )
    db.add(entry)
    return entry
