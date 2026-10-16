from datetime import datetime, timedelta, timezone

import pytest
from jose import JWTError, jwt

from app.config import get_settings
from app.core.security import ALGORITHM, decode_access_token, hash_password
from app.database import SessionLocal
from app.models.enums import UserRole
from app.models.user import User
from app.services.auth_service import login

TEST_PHONE = "00000099"
TEST_PASSWORD = "test-pass-123"


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def test_user(db):
    db.query(User).filter(User.phone == TEST_PHONE).delete()
    db.commit()
    user = User(
        phone=TEST_PHONE,
        password_hash=hash_password(TEST_PASSWORD),
        role=UserRole.DONOR,
    )
    db.add(user)
    db.commit()
    yield user
    db.query(User).filter(User.phone == TEST_PHONE).delete()
    db.commit()


def test_login_success_returns_token_with_role(db, test_user):
    token = login(db, TEST_PHONE, TEST_PASSWORD)
    assert token is not None
    payload = decode_access_token(token)
    assert payload["sub"] == str(test_user.id)
    assert payload["role"] == "donor"


def test_login_wrong_password_returns_none(db, test_user):
    assert login(db, TEST_PHONE, "wrong-password") is None


def test_expired_token_is_rejected():
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": "some-user-id",
            "role": "donor",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        settings.jwt_secret,
        algorithm=ALGORITHM,
    )
    with pytest.raises(JWTError):
        decode_access_token(expired)