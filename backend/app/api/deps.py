import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database import get_db
from app.models.enums import UserRole
from app.models.hospital import Hospital
from app.models.user import User
from app.services.auth_service import SUSPENDED_MESSAGE

bearer_scheme = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise unauthorized
    user = db.get(User, user_id)
    if user is None:
        raise unauthorized
    if not user.is_active:
        # Checked on every request, so suspending an account ends its existing tokens
        # at once. 401 so clients drop the session and go back to the login page.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=SUSPENDED_MESSAGE,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_role(*allowed: UserRole):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your role cannot do this",
            )
        return user

    return checker


def get_hospital_scope(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> uuid.UUID | None:
    """Returns the hospital the caller may access.
    None means no restriction (super admin)."""
    if user.role == UserRole.SUPER_ADMIN:
        return None
    if user.role == UserRole.HOSPITAL_STAFF:
        hospital_id = db.scalar(select(Hospital.id).where(Hospital.user_id == user.id))
        if hospital_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No hospital linked to this account",
            )
        return hospital_id
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Your role has no hospital scope",
    )


def get_caller_hospital(
    _user: User = Depends(require_role(UserRole.HOSPITAL_STAFF)),
    scope: uuid.UUID | None = Depends(get_hospital_scope),
) -> uuid.UUID:
    """The caller's own hospital id. Only hospital staff may use routes that need it."""
    if scope is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No hospital scope")
    return scope