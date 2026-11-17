import uuid

from jose import JWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    verify_password,
)
from app.models.user import User


def authenticate_user(db: Session, phone: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.phone == phone))
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def login(db: Session, phone: str, password: str) -> str | None:
    """Access token for valid credentials, or None."""
    user = authenticate_user(db, phone, password)
    if user is None:
        return None
    return create_access_token(subject=str(user.id), role=user.role.value)


def issue_tokens(user: User) -> tuple[str, str]:
    """A fresh (access token, refresh token) pair for user."""
    return (
        create_access_token(subject=str(user.id), role=user.role.value),
        create_refresh_token(subject=str(user.id)),
    )


def refresh(db: Session, refresh_token: str) -> tuple[str, str] | None:
    """Exchange a valid refresh token for a new pair, or None.

    The user is reloaded, so a suspended account or a changed role takes effect at the
    next refresh rather than lasting until the refresh token expires.
    """
    try:
        payload = decode_refresh_token(refresh_token)
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, KeyError, ValueError):
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return issue_tokens(user)
