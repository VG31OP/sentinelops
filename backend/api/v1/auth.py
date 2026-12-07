"""Authentication and Role-Based Access Control (RBAC) endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.core.database import DbSession
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.db import User
from app.models.schemas import TokenResponse, UserLoginRequest, UserOut, UserRegisterRequest
from services.audit import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])


def get_current_user(
    db: DbSession,
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    """Resolve and validate the current authenticated dashboard/API user."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
        )
    token = authorization.removeprefix("Bearer ").strip()
    claims = decode_access_token(token)
    user = db.query(User).filter(User.email == claims.get("sub")).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


def require_roles(*allowed_roles: str):
    """Dependency factory enforcing RBAC role membership."""

    def _checker(user: Annotated[User, Depends(get_current_user)]) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' lacks permission for this action",
            )
        return user

    return _checker


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegisterRequest, db: DbSession) -> UserOut:
    """Register a user. The very first user is automatically promoted to admin if none exist."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )
    user_count = db.query(User).count()
    assigned_role = "admin" if user_count == 0 else payload.role
    user = User(
        id=f"usr_{uuid.uuid4().hex[:12]}",
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=assigned_role,
    )
    db.add(user)
    record_audit(
        db,
        actor=payload.email,
        action="register_user",
        resource_type="user",
        resource_id=user.id,
        details=f"role={assigned_role}",
    )
    db.commit()
    db.refresh(user)
    return UserOut(id=user.id, email=user.email, role=user.role, created_at=user.created_at)


@router.post("/login", response_model=TokenResponse)
def login_user(payload: UserLoginRequest, db: DbSession) -> TokenResponse:
    """Authenticate with email and password and receive a signed JWT."""
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    token = create_access_token(subject=user.email, role=user.role)
    return TokenResponse(access_token=token, role=user.role, email=user.email)


@router.get("/me", response_model=UserOut)
def get_me(user: Annotated[User, Depends(get_current_user)]) -> UserOut:
    """Return the authenticated user profile."""
    return UserOut(id=user.id, email=user.email, role=user.role, created_at=user.created_at)
