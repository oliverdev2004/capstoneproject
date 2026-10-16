from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, verify_password
from app.models.user import User


def authenticate_user(db: Session, phone: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.phone == phone))
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def login(db: Session, phone: str, password: str) -> str | None:
    user = authenticate_user(db, phone, password)
    if user is None:
        return None
    return create_access_token(subject=str(user.id), role=user.role.value)