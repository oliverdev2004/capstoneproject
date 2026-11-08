"""Permission tests: hospitals only see their own data, roles only reach their routes.

get_db is overridden with a session inside a transaction that is rolled back, so the
routes' commits only release savepoints and nothing is ever written to the database.
Accounts are real rows and log in through /auth/login, so authentication is real too.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.enums import UserRole
from app.core.security import hash_password
from app.database import engine, get_db
from app.main import app
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.user import User
from tests.test_matching_service import make_donor_at

PASSWORD = "test-pass-123"
PHONE_A = "00000201"
PHONE_B = "00000202"
PHONE_DONOR = "00000203"
HOSPITAL_SITE = (33.89, 35.5)  # where the accounts fixture places both hospitals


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
def accounts(db: Session) -> None:
    """Hospital A and Hospital B, each with a staff login."""
    for phone, name in [(PHONE_A, "Hospital A"), (PHONE_B, "Hospital B")]:
        user = User(phone=phone, password_hash=hash_password(PASSWORD), role=UserRole.HOSPITAL_STAFF)
        db.add(user)
        db.flush()
        db.add(
            Hospital(
                user_id=user.id,
                name=name,
                phone=phone,
                address="Test Street, Beirut",
                latitude=33.89,
                longitude=35.5,
            )
        )
    db.flush()


def _login(client, phone):
    response = client.post("/auth/login", json={"phone": phone, "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_patient(client, headers):
    response = client.post(
        "/patients",
        json={"full_name": "Patient of A", "blood_type": "A+"},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _create_request(client, headers, patient_id):
    response = client.post(
        "/requests",
        json={"patient_id": patient_id, "urgency": "urgent", "units": 1},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _create_donor(client):
    response = client.post(
        "/donors",
        json={
            "phone": PHONE_DONOR,
            "password": PASSWORD,
            "full_name": "Permission Test Donor",
            "date_of_birth": "1995-05-05",
            "weight_kg": 70,
            "blood_type": "A+",
            "latitude": 33.89,
            "longitude": 35.5,
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def _create_match(db, request_id, donor_id):
    match = Match(request_id=request_id, donor_id=donor_id, score=0.1, distance_km=1.0)
    db.add(match)
    db.flush()
    return str(match.id)


def test_hospital_b_cannot_read_hospital_a_patient(client, accounts):
    a, b = _login(client, PHONE_A), _login(client, PHONE_B)
    patient_id = _create_patient(client, a)

    assert client.get(f"/patients/{patient_id}", headers=b).status_code == 404


def test_hospital_b_cannot_update_or_delete_hospital_a_patient(client, accounts):
    a, b = _login(client, PHONE_A), _login(client, PHONE_B)
    patient_id = _create_patient(client, a)

    assert client.patch(f"/patients/{patient_id}", json={"notes": "hacked"}, headers=b).status_code == 404
    assert client.delete(f"/patients/{patient_id}", headers=b).status_code == 404

    still_there = client.get(f"/patients/{patient_id}", headers=a)
    assert still_there.status_code == 200
    assert still_there.json()["notes"] is None


def test_patient_list_only_shows_own_hospital_patients(client, accounts):
    a, b = _login(client, PHONE_A), _login(client, PHONE_B)
    patient_id = _create_patient(client, a)

    listed_for_b = client.get("/patients", headers=b).json()
    assert all(patient["id"] != patient_id for patient in listed_for_b)


def test_hospital_b_cannot_create_request_for_hospital_a_patient(client, accounts):
    a, b = _login(client, PHONE_A), _login(client, PHONE_B)
    patient_id = _create_patient(client, a)

    response = client.post(
        "/requests",
        json={"patient_id": patient_id, "urgency": "urgent", "units": 1},
        headers=b,
    )
    assert response.status_code == 404


def test_request_list_only_shows_own_hospital_requests(client, accounts):
    a, b = _login(client, PHONE_A), _login(client, PHONE_B)
    request_id = _create_request(client, a, _create_patient(client, a))

    listed_for_b = client.get("/requests", headers=b).json()
    assert all(request["id"] != request_id for request in listed_for_b)


def test_hospital_b_cannot_see_hospital_a_suggestions(client, accounts):
    a, b = _login(client, PHONE_A), _login(client, PHONE_B)
    request_id = _create_request(client, a, _create_patient(client, a))

    # Another hospital's request is reported as missing, so its existence is not revealed.
    response = client.get(f"/requests/{request_id}/suggestions", headers=b)
    assert response.status_code == 404


def test_hospital_b_cannot_change_hospital_a_match_status(client, db, accounts):
    a, b = _login(client, PHONE_A), _login(client, PHONE_B)
    request_id = _create_request(client, a, _create_patient(client, a))
    match_id = _create_match(db, request_id, _create_donor(client))

    response = client.patch(f"/matches/{match_id}", json={"status": "contacted"}, headers=b)
    assert response.status_code == 404

    # The owning hospital can still make the change.
    response = client.patch(f"/matches/{match_id}", json={"status": "contacted"}, headers=a)
    assert response.status_code == 200


def test_donor_cannot_use_hospital_endpoints(client, accounts):
    _create_donor(client)
    donor = _login(client, PHONE_DONOR)

    assert client.get("/patients", headers=donor).status_code == 403
    assert client.get("/requests", headers=donor).status_code == 403
    assert client.get("/hospitals/me", headers=donor).status_code == 403


def test_hospital_cannot_use_donor_profile_endpoints(client, accounts):
    a = _login(client, PHONE_A)

    assert client.get("/donors/me", headers=a).status_code == 403


def test_hospital_update_rejects_unknown_fields(client, accounts):
    a, b = _login(client, PHONE_A), _login(client, PHONE_B)
    own = client.get("/hospitals/me", headers=a).json()
    other = client.get("/hospitals/me", headers=b).json()

    for body in ({"id": other["id"]}, {"user_id": other["id"], "name": "Taken over"}):
        assert client.patch("/hospitals/me", json=body, headers=a).status_code == 422

    assert client.get("/hospitals/me", headers=a).json() == own


def test_patient_update_rejects_unknown_fields(client, accounts):
    a, b = _login(client, PHONE_A), _login(client, PHONE_B)
    patient_id = _create_patient(client, a)
    other_hospital_id = client.get("/hospitals/me", headers=b).json()["id"]

    for body in ({"hospital_id": other_hospital_id}, {"id": patient_id, "notes": "moved"}):
        assert client.patch(f"/patients/{patient_id}", json=body, headers=a).status_code == 422

    still_there = client.get(f"/patients/{patient_id}", headers=a)
    assert still_there.status_code == 200
    assert still_there.json()["notes"] is None
    assert client.get(f"/patients/{patient_id}", headers=b).status_code == 404


def _contacted_match(client, db, headers, request_id, km):
    """A match for a new nearby donor on request_id, moved to CONTACTED."""
    donor = make_donor_at(db, HOSPITAL_SITE, km)
    match_id = _create_match(db, request_id, donor.id)
    response = client.patch(f"/matches/{match_id}", json={"status": "contacted"}, headers=headers)
    assert response.status_code == 200
    return match_id


def _donate(client, headers, match_id):
    response = client.patch(f"/matches/{match_id}", json={"status": "donated"}, headers=headers)
    assert response.status_code == 200


def test_patient_can_be_deleted_when_only_closed_requests_have_contacted_matches(
    client, db, accounts
):
    # A request only becomes FULFILLED through a donation, and a DONATED match always
    # blocks the delete, so the closed request here is a cancelled one.
    a = _login(client, PHONE_A)
    patient_id = _create_patient(client, a)
    request_id = _create_request(client, a, patient_id)
    _contacted_match(client, db, a, request_id, 1.0)
    assert client.post(f"/requests/{request_id}/cancel", headers=a).status_code == 200

    assert client.delete(f"/patients/{patient_id}", headers=a).status_code == 204
    assert client.get(f"/patients/{patient_id}", headers=a).status_code == 404


def test_contacted_match_on_open_request_blocks_patient_delete(client, db, accounts):
    a = _login(client, PHONE_A)
    patient_id = _create_patient(client, a)
    request_id = _create_request(client, a, patient_id)
    _contacted_match(client, db, a, request_id, 1.0)

    assert client.delete(f"/patients/{patient_id}", headers=a).status_code == 409
    assert client.get(f"/patients/{patient_id}", headers=a).status_code == 200


def test_donated_match_blocks_patient_delete(client, db, accounts):
    # 1-unit request, two donors contacted, the first donates: the request is
    # FULFILLED and the second donor stays CONTACTED. The donation keeps it blocked.
    a = _login(client, PHONE_A)
    patient_id = _create_patient(client, a)
    request_id = _create_request(client, a, patient_id)
    first = _contacted_match(client, db, a, request_id, 1.0)
    _contacted_match(client, db, a, request_id, 2.0)
    _donate(client, a, first)
    statuses = [r["status"] for r in client.get("/requests", headers=a).json() if r["id"] == request_id]
    assert statuses == ["fulfilled"]

    assert client.delete(f"/patients/{patient_id}", headers=a).status_code == 409
    assert client.get(f"/patients/{patient_id}", headers=a).status_code == 200


def test_requests_without_a_login_are_rejected(client, accounts):
    assert client.get("/patients").status_code == 401
    assert client.get("/requests").status_code == 401
    assert client.get("/hospitals/me").status_code == 401
    assert client.get("/donors/me").status_code == 401
