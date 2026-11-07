import pytest
from fastapi.testclient import TestClient

from app.core.enums import UserRole
from app.core.security import hash_password
from app.database import SessionLocal
from app.main import app
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.user import User

client = TestClient(app)

PASSWORD = "test-pass-123"
PHONE_A = "00000201"
PHONE_B = "00000202"
PHONE_DONOR = "00000203"
TEST_PHONES = [PHONE_A, PHONE_B, PHONE_DONOR]


def _cleanup():
    # Deleting the users cascades to hospitals, patients, requests, donors and matches.
    db = SessionLocal()
    try:
        db.query(User).filter(User.phone.in_(TEST_PHONES)).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


@pytest.fixture
def accounts():
    _cleanup()
    db = SessionLocal()
    try:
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
        db.commit()
    finally:
        db.close()
    yield
    _cleanup()


def _login(phone):
    response = client.post("/auth/login", json={"phone": phone, "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_patient(headers):
    response = client.post(
        "/patients",
        json={"full_name": "Patient of A", "blood_type": "A+"},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _create_request(headers, patient_id):
    response = client.post(
        "/requests",
        json={"patient_id": patient_id, "urgency": "urgent", "units": 1},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _create_donor():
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


def _create_match(request_id, donor_id):
    db = SessionLocal()
    try:
        match = Match(request_id=request_id, donor_id=donor_id, score=0.1, distance_km=1.0)
        db.add(match)
        db.commit()
        return str(match.id)
    finally:
        db.close()


def test_hospital_b_cannot_read_hospital_a_patient(accounts):
    a, b = _login(PHONE_A), _login(PHONE_B)
    patient_id = _create_patient(a)

    assert client.get(f"/patients/{patient_id}", headers=b).status_code == 403


def test_hospital_b_cannot_update_or_delete_hospital_a_patient(accounts):
    a, b = _login(PHONE_A), _login(PHONE_B)
    patient_id = _create_patient(a)

    assert client.patch(f"/patients/{patient_id}", json={"notes": "hacked"}, headers=b).status_code == 403
    assert client.delete(f"/patients/{patient_id}", headers=b).status_code == 403

    still_there = client.get(f"/patients/{patient_id}", headers=a)
    assert still_there.status_code == 200
    assert still_there.json()["notes"] is None


def test_patient_list_only_shows_own_hospital_patients(accounts):
    a, b = _login(PHONE_A), _login(PHONE_B)
    patient_id = _create_patient(a)

    listed_for_b = client.get("/patients", headers=b).json()
    assert all(patient["id"] != patient_id for patient in listed_for_b)


def test_hospital_b_cannot_create_request_for_hospital_a_patient(accounts):
    a, b = _login(PHONE_A), _login(PHONE_B)
    patient_id = _create_patient(a)

    response = client.post(
        "/requests",
        json={"patient_id": patient_id, "urgency": "urgent", "units": 1},
        headers=b,
    )
    assert response.status_code == 403


def test_request_list_only_shows_own_hospital_requests(accounts):
    a, b = _login(PHONE_A), _login(PHONE_B)
    request_id = _create_request(a, _create_patient(a))

    listed_for_b = client.get("/requests", headers=b).json()
    assert all(request["id"] != request_id for request in listed_for_b)


def test_hospital_b_cannot_see_hospital_a_suggestions(accounts):
    a, b = _login(PHONE_A), _login(PHONE_B)
    request_id = _create_request(a, _create_patient(a))

    # Another hospital's request is reported as missing, so its existence is not revealed.
    response = client.get(f"/requests/{request_id}/suggestions", headers=b)
    assert response.status_code == 404


def test_hospital_b_cannot_change_hospital_a_match_status(accounts):
    a, b = _login(PHONE_A), _login(PHONE_B)
    request_id = _create_request(a, _create_patient(a))
    match_id = _create_match(request_id, _create_donor())

    response = client.patch(f"/matches/{match_id}", json={"status": "contacted"}, headers=b)
    assert response.status_code == 403

    # The owning hospital can still make the change.
    response = client.patch(f"/matches/{match_id}", json={"status": "contacted"}, headers=a)
    assert response.status_code == 200


def test_donor_cannot_use_hospital_endpoints(accounts):
    _create_donor()
    donor = _login(PHONE_DONOR)

    assert client.get("/patients", headers=donor).status_code == 403
    assert client.get("/requests", headers=donor).status_code == 403
    assert client.get("/hospitals/me", headers=donor).status_code == 403


def test_hospital_cannot_use_donor_profile_endpoints(accounts):
    a = _login(PHONE_A)

    assert client.get("/donors/me", headers=a).status_code == 403


def test_requests_without_a_login_are_rejected(accounts):
    assert client.get("/patients").status_code == 401
    assert client.get("/requests").status_code == 401
    assert client.get("/hospitals/me").status_code == 401
    assert client.get("/donors/me").status_code == 401
