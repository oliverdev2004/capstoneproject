"""HTTP tests for POST /matching/run and GET /requests/{id}/suggestions.

get_db is overridden with a session inside a transaction that is rolled back, so the
route's commit only releases a savepoint and nothing persists. Users are real rows
with real tokens from app.core.security, so the permission checks run for real.
"""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import BloodType, MatchStatus
from app.core.security import create_access_token
from app.database import engine, get_db
from app.main import app
from app.models.enums import UserRole
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.user import User
from tests.test_matching_service import (
    SITE_A,
    SITE_B,
    make_donor_at,
    make_hospital,
    make_match,
    make_request,
    new_user,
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


def auth(user: User) -> Headers:
    token = create_access_token(subject=str(user.id), role=user.role.value)
    return {"Authorization": f"Bearer {token}"}


def staff_of(db: Session, hospital: Hospital) -> Headers:
    return auth(db.get(User, hospital.user_id))


def user_with_role(db: Session, role: UserRole) -> Headers:
    user = new_user(role)
    db.add(user)
    db.flush()
    return auth(user)


@pytest.fixture
def hospital_a(db: Session) -> Hospital:
    return make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])


@pytest.fixture
def hospital_b(db: Session) -> Hospital:
    return make_hospital(db, lat=SITE_B[0], lon=SITE_B[1])


def run(client: TestClient, headers: Headers, request_ids: list[uuid.UUID] | None = None):
    body = None if request_ids is None else {"request_ids": [str(r) for r in request_ids]}
    return client.post("/matching/run", json=body, headers=headers)


def suggestions(client: TestClient, headers: Headers, request_id: uuid.UUID):
    return client.get(f"/requests/{request_id}/suggestions", headers=headers)


def suggested_rows(db: Session, request_ids: list[uuid.UUID]) -> list[Match]:
    stmt = select(Match).where(
        Match.request_id.in_(request_ids), Match.status == MatchStatus.SUGGESTED
    )
    return list(db.scalars(stmt).all())


# --- POST /matching/run -------------------------------------------------------------


def test_hospital_run_counts_match_created_rows(
    client: TestClient, db: Session, hospital_a: Hospital
) -> None:
    two_units = make_request(db, hospital_a, units=2)
    one_unit = make_request(db, hospital_a, units=1)
    make_donor_at(db, SITE_A, 5.0)
    make_donor_at(db, SITE_A, 10.0)

    response = run(client, staff_of(db, hospital_a))

    assert response.status_code == 200, response.text
    body = response.json()
    rows = suggested_rows(db, [two_units.id, one_unit.id])
    assert body["matched_units"] == len(rows) == 2
    assert body["patient_unit_count"] == 3
    assert body["candidate_count"] == 2
    assert sum(u["units_unfilled"] for u in body["unmatched_units"]) == 1
    assert body["total_cost"] > 0


def test_hospital_run_leaves_other_hospital_alone(
    client: TestClient, db: Session, hospital_a: Hospital, hospital_b: Hospital
) -> None:
    make_request(db, hospital_a)
    make_donor_at(db, SITE_A, 5.0)
    other_request = make_request(db, hospital_b)
    other_donor = make_donor_at(db, SITE_B, 5.0)
    other_match = make_match(db, other_request, other_donor, MatchStatus.SUGGESTED)

    response = run(client, staff_of(db, hospital_a))

    assert response.status_code == 200, response.text
    assert response.json()["patient_unit_count"] == 1
    assert [m.id for m in suggested_rows(db, [other_request.id])] == [other_match.id]


def test_hospital_cannot_run_another_hospitals_request(
    client: TestClient, db: Session, hospital_a: Hospital, hospital_b: Hospital
) -> None:
    other_request = make_request(db, hospital_b)

    response = run(client, staff_of(db, hospital_a), [other_request.id])

    assert response.status_code == 404


def test_super_admin_runs_system_wide(
    client: TestClient, db: Session, hospital_a: Hospital, hospital_b: Hospital
) -> None:
    request_a = make_request(db, hospital_a)
    request_b = make_request(db, hospital_b)
    donor_a = make_donor_at(db, SITE_A, 5.0)
    donor_b = make_donor_at(db, SITE_B, 5.0)

    response = run(client, user_with_role(db, UserRole.SUPER_ADMIN))

    assert response.status_code == 200, response.text
    pairs = {(m.request_id, m.donor_id) for m in suggested_rows(db, [request_a.id, request_b.id])}
    assert pairs == {(request_a.id, donor_a.id), (request_b.id, donor_b.id)}


def test_shortfall_reported_per_request(
    client: TestClient, db: Session, hospital_a: Hospital
) -> None:
    request = make_request(db, hospital_a, units=3)
    make_donor_at(db, SITE_A, 5.0)

    body = run(client, staff_of(db, hospital_a)).json()

    assert body["matched_units"] == 1
    assert body["unmatched_units"] == [{"request_id": str(request.id), "units_unfilled": 2}]


# --- GET /requests/{id}/suggestions -------------------------------------------------


def test_suggestions_lowest_score_first(
    client: TestClient, db: Session, hospital_a: Hospital
) -> None:
    request = make_request(db, hospital_a, units=3)
    donors = [make_donor_at(db, SITE_A, km) for km in (30.0, 5.0, 15.0)]
    headers = staff_of(db, hospital_a)
    assert run(client, headers).status_code == 200

    response = suggestions(client, headers, request.id)

    assert response.status_code == 200, response.text
    body = response.json()
    scores = [s["score"] for s in body["suggestions"]]
    assert scores == sorted(scores)
    assert [s["donor_id"] for s in body["suggestions"]] == [
        str(donors[1].id), str(donors[2].id), str(donors[0].id)
    ]
    assert body["units_needed"] == body["units_matched"] == 3
    assert body["patient_blood_type"] == BloodType.A_POS.value
    first = body["suggestions"][0]
    assert first["full_name"] == donors[1].full_name
    assert first["phone"] == db.get(User, donors[1].user_id).phone


def test_suggestions_only_include_matched_donors(
    client: TestClient, db: Session, hospital_a: Hospital
) -> None:
    request = make_request(db, hospital_a, units=1)
    chosen = make_donor_at(db, SITE_A, 2.0)
    unchosen = [
        make_donor_at(db, SITE_A, 20.0),  # compatible but not needed
        make_donor_at(db, SITE_A, 3.0, blood_type=BloodType.B_POS),  # incompatible
        make_donor_at(db, SITE_A, 80.0),  # out of range
    ]
    headers = staff_of(db, hospital_a)
    assert run(client, headers).status_code == 200

    response = suggestions(client, headers, request.id)

    assert [s["donor_id"] for s in response.json()["suggestions"]] == [str(chosen.id)]
    for donor in unchosen:
        assert str(donor.id) not in response.text
        assert db.get(User, donor.user_id).phone not in response.text


def test_other_hospitals_suggestions_are_404(
    client: TestClient, db: Session, hospital_a: Hospital, hospital_b: Hospital
) -> None:
    other_request = make_request(db, hospital_b)

    response = suggestions(client, staff_of(db, hospital_a), other_request.id)

    assert response.status_code == 404


def test_super_admin_reads_any_suggestions(
    client: TestClient, db: Session, hospital_b: Hospital
) -> None:
    request = make_request(db, hospital_b)

    response = suggestions(client, user_with_role(db, UserRole.SUPER_ADMIN), request.id)

    assert response.status_code == 200
    assert response.json()["suggestions"] == []


# --- shared -------------------------------------------------------------------------


def test_unknown_request_is_404(client: TestClient, db: Session) -> None:
    admin = user_with_role(db, UserRole.SUPER_ADMIN)
    missing = uuid.uuid4()

    assert suggestions(client, admin, missing).status_code == 404
    assert run(client, admin, [missing]).status_code == 404


def test_donor_is_forbidden(client: TestClient, db: Session, hospital_a: Hospital) -> None:
    request = make_request(db, hospital_a)
    donor = user_with_role(db, UserRole.DONOR)

    assert run(client, donor).status_code == 403
    assert run(client, donor, [request.id]).status_code == 403
    assert suggestions(client, donor, request.id).status_code == 403


def test_unauthenticated_is_401(client: TestClient, db: Session, hospital_a: Hospital) -> None:
    request = make_request(db, hospital_a)

    assert run(client, {}).status_code == 401
    assert suggestions(client, {}, request.id).status_code == 401
    bad = {"Authorization": "Bearer not-a-token"}
    assert run(client, bad).status_code == 401
    assert suggestions(client, bad, request.id).status_code == 401
