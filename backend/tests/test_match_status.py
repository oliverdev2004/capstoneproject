"""HTTP tests for match status changes that depend on the request's status.

get_db is overridden with a session inside a transaction that is rolled back, so the
routes' commits only release savepoints and nothing persists.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.enums import MatchStatus, RequestStatus
from app.core.security import create_access_token
from app.database import engine, get_db
from app.main import app
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.user import User
from tests.test_matching_service import (
    SITE_A,
    make_donor_at,
    make_hospital,
    make_match,
    make_request,
)

Headers = dict[str, str]


@pytest.fixture
def db() -> Iterator[Session]:
    """Session bound to an outer transaction that is always rolled back."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    """TestClient whose get_db yields the rolled-back test session."""

    def override_get_db() -> Iterator[Session]:
        yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def hospital(db: Session) -> Hospital:
    return make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])


@pytest.fixture
def headers(db: Session, hospital: Hospital) -> Headers:
    user = db.get(User, hospital.user_id)
    token = create_access_token(subject=str(user.id), role=user.role.value)
    return {"Authorization": f"Bearer {token}"}


def set_status(client: TestClient, headers: Headers, match: Match, new: MatchStatus):
    return client.patch(f"/matches/{match.id}", json={"status": new.value}, headers=headers)


def test_donation_rejected_once_request_is_fulfilled(
    client: TestClient, db: Session, hospital: Hospital, headers: Headers
) -> None:
    request = make_request(db, hospital, units=1)
    first_donor = make_donor_at(db, SITE_A, 1.0)
    second_donor = make_donor_at(db, SITE_A, 2.0)
    first = make_match(db, request, first_donor, MatchStatus.SUGGESTED)
    second = make_match(db, request, second_donor, MatchStatus.SUGGESTED)
    assert set_status(client, headers, first, MatchStatus.CONTACTED).status_code == 200
    assert set_status(client, headers, second, MatchStatus.CONTACTED).status_code == 200

    assert set_status(client, headers, first, MatchStatus.DONATED).status_code == 200
    db.expire_all()
    assert db.get(BloodRequest, request.id).status is RequestStatus.FULFILLED

    response = set_status(client, headers, second, MatchStatus.DONATED)

    assert response.status_code == 409
    assert "fulfilled" in response.json()["detail"]
    db.expire_all()
    assert db.get(Match, second.id).status is MatchStatus.CONTACTED
    assert db.get(Donor, second_donor.id).last_donated_on is None


def test_donation_rejected_on_cancelled_request(
    client: TestClient, db: Session, hospital: Hospital, headers: Headers
) -> None:
    request = make_request(db, hospital, units=1)
    donor = make_donor_at(db, SITE_A, 1.0)
    match = make_match(db, request, donor, MatchStatus.SUGGESTED)
    assert set_status(client, headers, match, MatchStatus.CONTACTED).status_code == 200
    cancel = client.post(f"/requests/{request.id}/cancel", headers=headers)
    assert cancel.status_code == 200, cancel.text

    response = set_status(client, headers, match, MatchStatus.DONATED)

    assert response.status_code == 409
    assert "cancelled" in response.json()["detail"]
    db.expire_all()
    assert db.get(Match, match.id).status is MatchStatus.CONTACTED
    assert db.get(Donor, donor.id).last_donated_on is None
