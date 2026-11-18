"""Super admin hospital management: create, edit, suspend and reactivate hospitals.

Reuses the rolled-back session and helpers from test_permissions, so nothing is written.
"""

import uuid

import pytest
from sqlalchemy import select

from app.core.enums import MatchStatus, UserRole
from app.core.security import hash_password, verify_password
from app.models.blood_request import BloodRequest
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.patient import Patient
from app.models.user import User
from app.services.auth_service import SUSPENDED_MESSAGE
from tests.test_permissions import (  # noqa: F401  (fixtures are used by name)
    PASSWORD,
    PHONE_A,
    PHONE_DONOR,
    _create_donor,
    _create_match,
    _create_patient,
    _create_request,
    _login,
    accounts,
    client,
    db,
)

PHONE_ADMIN = "00000210"
PHONE_NEW_STAFF = "00000211"
NEW_HOSPITAL = {
    "name": "Test General Hospital",
    "address": "Test Avenue, Beirut",
    "latitude": 33.9,
    "longitude": 35.51,
    "staff_phone": PHONE_NEW_STAFF,
    "password": "staff-pass-123",
}


@pytest.fixture
def admin(db, accounts) -> None:
    """A super admin account, plus hospitals A and B from the accounts fixture."""
    db.add(User(phone=PHONE_ADMIN, password_hash=hash_password(PASSWORD), role=UserRole.SUPER_ADMIN))
    db.flush()


@pytest.fixture
def admin_headers(client, admin):
    return _login(client, PHONE_ADMIN)


def _hospital_a_id(db):
    user_id = db.scalar(select(User.id).where(User.phone == PHONE_A))
    return str(db.scalar(select(Hospital.id).where(Hospital.user_id == user_id)))


def _create(client, headers, **changes):
    return client.post("/admin/hospitals", json={**NEW_HOSPITAL, **changes}, headers=headers)


# --- who may call the admin endpoints ---------------------------------------------

def _admin_endpoints(hospital_id):
    return [
        ("get", "/admin/hospitals", None),
        ("post", "/admin/hospitals", NEW_HOSPITAL),
        ("get", f"/admin/hospitals/{hospital_id}", None),
        ("patch", f"/admin/hospitals/{hospital_id}", {"name": "Renamed"}),
        ("post", f"/admin/hospitals/{hospital_id}/suspend", None),
        ("post", f"/admin/hospitals/{hospital_id}/reactivate", None),
    ]


def test_hospital_staff_get_403_on_every_admin_endpoint(client, db, admin):
    headers = _login(client, PHONE_A)
    for method, path, body in _admin_endpoints(_hospital_a_id(db)):
        response = client.request(method, path, json=body, headers=headers)
        assert response.status_code == 403, (method, path, response.text)


def test_donor_gets_403_on_every_admin_endpoint(client, db, admin):
    _create_donor(client)
    headers = _login(client, PHONE_DONOR)
    for method, path, body in _admin_endpoints(_hospital_a_id(db)):
        response = client.request(method, path, json=body, headers=headers)
        assert response.status_code == 403, (method, path, response.text)


def test_no_token_gets_401_on_every_admin_endpoint(client, db, admin):
    for method, path, body in _admin_endpoints(_hospital_a_id(db)):
        response = client.request(method, path, json=body)
        assert response.status_code == 401, (method, path, response.text)


# --- create ----------------------------------------------------------------------------

def test_admin_creates_hospital_and_staff_login(client, db, admin_headers):
    response = _create(client, admin_headers)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == NEW_HOSPITAL["name"]
    assert body["staff_phone"] == PHONE_NEW_STAFF
    assert body["phone"] == PHONE_NEW_STAFF
    assert body["status"] == "active"
    assert body["patient_count"] == 0 and body["open_request_count"] == 0

    user = db.scalar(select(User).where(User.phone == PHONE_NEW_STAFF))
    assert user.role == UserRole.HOSPITAL_STAFF
    # Hashed the same way as every other password.
    assert user.password_hash != NEW_HOSPITAL["password"]
    assert verify_password(NEW_HOSPITAL["password"], user.password_hash)


def test_new_staff_can_log_in_and_see_their_hospital(client, admin_headers):
    hospital_id = _create(client, admin_headers).json()["id"]
    login = client.post(
        "/auth/login", json={"phone": PHONE_NEW_STAFF, "password": NEW_HOSPITAL["password"]}
    )
    assert login.status_code == 200
    me = client.get("/hospitals/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert me.status_code == 200
    assert me.json()["id"] == hospital_id


@pytest.mark.parametrize("taken", [PHONE_A, PHONE_DONOR, PHONE_ADMIN])
def test_duplicate_phone_is_409(client, admin_headers, taken):
    if taken == PHONE_DONOR:
        _create_donor(client)
    response = _create(client, admin_headers, staff_phone=taken)
    assert response.status_code == 409
    assert response.json()["detail"] == "Phone number already registered"


def test_creating_the_same_hospital_twice_is_409(client, admin_headers):
    assert _create(client, admin_headers).status_code == 201
    assert _create(client, admin_headers).status_code == 409


@pytest.mark.parametrize(
    "changes",
    [
        {"staff_phone": "1234567"},
        {"staff_phone": "1234567a"},
        {"password": "short"},
        {"latitude": 90.5},
        {"longitude": -180.5},
        {"name": "A"},
        {"address": "abc"},
        {"name": None},
        {"is_active": False},  # unknown field
    ],
)
def test_invalid_create_is_422(client, admin_headers, changes):
    assert _create(client, admin_headers, **changes).status_code == 422


def test_create_without_a_required_field_is_422(client, admin_headers):
    body = {k: v for k, v in NEW_HOSPITAL.items() if k != "address"}
    assert client.post("/admin/hospitals", json=body, headers=admin_headers).status_code == 422


# --- list, get, update -------------------------------------------------------------------

def test_list_shows_status_staff_phone_and_counts(client, db, admin_headers):
    a = _login(client, PHONE_A)
    patient_id = _create_patient(client, a)
    _create_request(client, a, patient_id)
    _create_patient(client, a)

    hospitals = {h["id"]: h for h in client.get("/admin/hospitals", headers=admin_headers).json()}
    hospital_a = hospitals[_hospital_a_id(db)]
    assert hospital_a["staff_phone"] == PHONE_A
    assert hospital_a["status"] == "active"
    assert hospital_a["patient_count"] == 2
    assert hospital_a["open_request_count"] == 1


def test_get_one_hospital_and_404(client, db, admin_headers):
    hospital_id = _hospital_a_id(db)
    response = client.get(f"/admin/hospitals/{hospital_id}", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["name"] == "Hospital A"
    missing = client.get(f"/admin/hospitals/{uuid.uuid4()}", headers=admin_headers)
    assert missing.status_code == 404


def test_update_hospital_details(client, db, admin_headers):
    hospital_id = _hospital_a_id(db)
    response = client.patch(
        f"/admin/hospitals/{hospital_id}",
        json={"name": "Hospital A North", "address": "New Street, Beirut", "latitude": 33.95, "longitude": 35.6},
        headers=admin_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["address"], body["latitude"], body["longitude"]) == (
        "Hospital A North", "New Street, Beirut", 33.95, 35.6,
    )
    assert body["staff_phone"] == PHONE_A  # untouched


@pytest.mark.parametrize(
    "body",
    [{"phone": "00000299"}, {"staff_phone": "00000299"}, {"status": "suspended"}, {"name": None}, {"latitude": 91}],
)
def test_invalid_update_is_422(client, db, admin_headers, body):
    response = client.patch(f"/admin/hospitals/{_hospital_a_id(db)}", json=body, headers=admin_headers)
    assert response.status_code == 422


def test_update_unknown_hospital_is_404(client, admin_headers):
    response = client.patch(f"/admin/hospitals/{uuid.uuid4()}", json={"name": "X Y"}, headers=admin_headers)
    assert response.status_code == 404


# --- suspend and reactivate ------------------------------------------------------------

def test_suspend_blocks_login_and_existing_tokens_but_keeps_data(client, db, admin_headers):
    hospital_id = _hospital_a_id(db)
    login = client.post("/auth/login", json={"phone": PHONE_A, "password": PASSWORD}).json()
    staff = {"Authorization": f"Bearer {login['access_token']}"}
    patient_id = _create_patient(client, staff)
    request_id = _create_request(client, staff, patient_id)

    response = client.post(f"/admin/hospitals/{hospital_id}/suspend", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["status"] == "suspended"

    # Login with the right password: refused, with the reason.
    refused = client.post("/auth/login", json={"phone": PHONE_A, "password": PASSWORD})
    assert refused.status_code == 403
    assert refused.json()["detail"] == SUSPENDED_MESSAGE
    # Wrong password: the usual message, so the account's state is not revealed.
    wrong = client.post("/auth/login", json={"phone": PHONE_A, "password": "not-the-password"})
    assert wrong.status_code == 401
    assert wrong.json()["detail"] == "Invalid phone or password"

    # The access token issued before the suspension stops working on the next request.
    me = client.get("/hospitals/me", headers=staff)
    assert me.status_code == 401
    assert me.json()["detail"] == SUSPENDED_MESSAGE
    assert client.get("/patients", headers=staff).status_code == 401
    # So does the refresh token.
    renewed = client.post("/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert renewed.status_code == 401
    assert renewed.json()["detail"] == SUSPENDED_MESSAGE

    # Nothing is deleted, and the request stays open.
    assert db.get(Patient, uuid.UUID(patient_id)) is not None
    assert db.get(BloodRequest, uuid.UUID(request_id)).status.value == "open"
    after = client.get(f"/admin/hospitals/{hospital_id}", headers=admin_headers).json()
    assert after["patient_count"] == 1 and after["open_request_count"] == 1


def test_suspending_twice_is_409(client, db, admin_headers):
    hospital_id = _hospital_a_id(db)
    assert client.post(f"/admin/hospitals/{hospital_id}/suspend", headers=admin_headers).status_code == 200
    again = client.post(f"/admin/hospitals/{hospital_id}/suspend", headers=admin_headers)
    assert again.status_code == 409
    assert again.json()["detail"] == "Hospital is already suspended"


def test_reactivating_an_active_hospital_is_409(client, db, admin_headers):
    response = client.post(f"/admin/hospitals/{_hospital_a_id(db)}/reactivate", headers=admin_headers)
    assert response.status_code == 409
    assert response.json()["detail"] == "Hospital is already active"


def test_reactivate_restores_login(client, db, admin_headers):
    hospital_id = _hospital_a_id(db)
    client.post(f"/admin/hospitals/{hospital_id}/suspend", headers=admin_headers)
    response = client.post(f"/admin/hospitals/{hospital_id}/reactivate", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["status"] == "active"
    staff = _login(client, PHONE_A)
    assert client.get("/hospitals/me", headers=staff).status_code == 200


def test_suspend_and_reactivate_unknown_hospital_is_404(client, admin_headers):
    for action in ("suspend", "reactivate"):
        response = client.post(f"/admin/hospitals/{uuid.uuid4()}/{action}", headers=admin_headers)
        assert response.status_code == 404


# --- matching and a suspended hospital ---------------------------------------------------

def test_matching_skips_a_suspended_hospital_and_keeps_its_suggestions(client, db, admin_headers):
    hospital_id = _hospital_a_id(db)
    staff = _login(client, PHONE_A)
    request_id = _create_request(client, staff, _create_patient(client, staff))
    donor_id = _create_donor(client)
    match_id = _create_match(db, request_id, donor_id)

    client.post(f"/admin/hospitals/{hospital_id}/suspend", headers=admin_headers)
    run = client.post("/matching/run", json={"request_ids": [request_id]}, headers=admin_headers)
    assert run.status_code == 200
    # The suspended hospital's request was not matched...
    assert run.json()["patient_unit_count"] == 0
    # ...and its existing suggestion was neither replaced nor deleted.
    kept = db.scalars(select(Match).where(Match.request_id == uuid.UUID(request_id))).all()
    assert [str(m.id) for m in kept] == [match_id]
    assert kept[0].status == MatchStatus.SUGGESTED

    client.post(f"/admin/hospitals/{hospital_id}/reactivate", headers=admin_headers)
    run = client.post("/matching/run", json={"request_ids": [request_id]}, headers=admin_headers)
    assert run.status_code == 200
    assert run.json()["patient_unit_count"] == 1
    assert run.json()["matched_units"] == 1
