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

SUSPENDED_MESSAGE = "This account has been suspended. Contact the system administrator."


class AccountSuspended(Exception):
    """The credentials or token are valid, but the account has been suspended."""


def authenticate_user(db: Session, phone: str, password: str) -> User | None:
    """The user for valid credentials, or None.

    Raises AccountSuspended when the password is right but the account is suspended.
    The password is checked first, so only someone who knows it learns the account is
    suspended.
    """
    user = db.scalar(select(User).where(User.phone == phone))
    if user is None or not verify_password(password, user.password_hash):
        return None
    if not user.is_active:
        raise AccountSuspended(user.id)
    return user


def login(db: Session, phone: str, password: str) -> str | None:
    """Access token for valid credentials of an active account, or None."""
    try:
        user = authenticate_user(db, phone, password)
    except AccountSuspended:
        return None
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
    next refresh rather than lasting until the refresh token expires. Raises
    AccountSuspended for a valid token of a suspended account.
    """
    try:
        payload = decode_refresh_token(refresh_token)
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, KeyError, ValueError):
        return None
    user = db.get(User, user_id)
    if user is None:
        return None
    if not user.is_active:
        raise AccountSuspended(user.id)
    return issue_tokens(user)
