from datetime import datetime, timedelta, timezone
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jose import JWTError, jwt

from app.config import get_settings

ALGORITHM = "HS256"
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


ACCESS_TYPE = "access"
REFRESH_TYPE = "refresh"


def create_access_token(subject: str, role: str) -> str:
    settings = get_settings()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    payload: dict[str, Any] = {"sub": subject, "role": role, "type": ACCESS_TYPE, "exp": expires_at}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def create_refresh_token(subject: str) -> str:
    """Long-lived token that can only be exchanged at /auth/refresh for a new pair."""
    settings = get_settings()
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_days)
    payload: dict[str, Any] = {"sub": subject, "type": REFRESH_TYPE, "exp": expires_at}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def _decode(token: str, expected_type: str) -> dict[str, Any]:
    settings = get_settings()
    # Raises JWTError if the token is invalid or expired
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
    # Tokens issued before the "type" claim existed are access tokens.
    if payload.get("type", ACCESS_TYPE) != expected_type:
        raise JWTError(f"Expected a {expected_type} token")
    return payload


def decode_access_token(token: str) -> dict[str, Any]:
    """Payload of a valid access token. A refresh token is rejected."""
    return _decode(token, ACCESS_TYPE)


def decode_refresh_token(token: str) -> dict[str, Any]:
    """Payload of a valid refresh token. An access token is rejected."""
    return _decode(token, REFRESH_TYPE)