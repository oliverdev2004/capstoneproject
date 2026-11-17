"""Refresh tokens and the donor's own eligibility and history endpoints.

Reuses the rolled-back session and helpers from test_permissions, so nothing is written.
"""

from datetime import date, datetime, timedelta, timezone

from jose import jwt

from app.config import get_settings
from app.core.security import ALGORITHM, create_refresh_token
from app.models.donor import Donor
from app.models.user import User
from tests.test_permissions import (  # noqa: F401  (fixtures are used by name)
    PASSWORD,
    PHONE_A,
    PHONE_B,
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


def _tokens(client, phone):
    response = client.post("/auth/login", json={"phone": phone, "password": PASSWORD})
    assert response.status_code == 200
    return response.json()


# --- refresh -----------------------------------------------------------------


def test_login_returns_access_and_refresh_tokens(client):
    _create_donor(client)
    body = _tokens(client, PHONE_DONOR)
    assert body["access_token"] and body["refresh_token"]
    assert body["token_type"] == "bearer"


def test_refresh_returns_a_working_access_token(client):
    _create_donor(client)
    refresh_token = _tokens(client, PHONE_DONOR)["refresh_token"]

    response = client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 200
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert client.get("/donors/me", headers=headers).status_code == 200


def test_refresh_token_cannot_be_used_as_access_token(client):
    _create_donor(client)
    refresh_token = _tokens(client, PHONE_DONOR)["refresh_token"]

    headers = {"Authorization": f"Bearer {refresh_token}"}
    assert client.get("/donors/me", headers=headers).status_code == 401


def test_access_token_cannot_be_used_to_refresh(client):
    _create_donor(client)
    access_token = _tokens(client, PHONE_DONOR)["access_token"]

    response = client.post("/auth/refresh", json={"refresh_token": access_token})
    assert response.status_code == 401


def test_expired_refresh_token_is_rejected(client):
    _create_donor(client)
    settings = get_settings()
    expired = jwt.encode(
        {"sub": "00000000-0000-0000-0000-000000000000", "type": "refresh",
         "exp": datetime.now(timezone.utc) - timedelta(days=1)},
        settings.jwt_secret,
        algorithm=ALGORITHM,
    )
    assert client.post("/auth/refresh", json={"refresh_token": expired}).status_code == 401


def test_suspended_user_cannot_refresh(client, db):
    _create_donor(client)
    refresh_token = _tokens(client, PHONE_DONOR)["refresh_token"]
    user = db.query(User).filter(User.phone == PHONE_DONOR).one()
    user.is_active = False
    db.flush()

    response = client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 401


def test_refresh_for_deleted_user_is_rejected(client):
    token = create_refresh_token("00000000-0000-0000-0000-000000000000")
    assert client.post("/auth/refresh", json={"refresh_token": token}).status_code == 401


# --- eligibility -------------------------------------------------------------


def test_new_donor_is_eligible(client):
    _create_donor(client)
    response = client.get("/donors/me/eligibility", headers=_login(client, PHONE_DONOR))
    assert response.status_code == 200
    assert response.json() == {"status": "eligible", "reasons": [], "next_eligible_on": None}


def test_recent_donor_sees_next_eligible_date(client, db):
    donor_id = _create_donor(client)
    donated = date.today() - timedelta(days=10)
    db.get(Donor, donor_id).last_donated_on = donated
    db.flush()

    body = client.get("/donors/me/eligibility", headers=_login(client, PHONE_DONOR)).json()
    assert body["status"] == "temporarily_deferred"
    assert body["next_eligible_on"] == (donated + timedelta(days=56)).isoformat()


def test_hospital_cannot_read_donor_eligibility(client, accounts):
    response = client.get("/donors/me/eligibility", headers=_login(client, PHONE_A))
    assert response.status_code == 403


# --- history -----------------------------------------------------------------


def test_history_lists_own_matches_with_hospital_name(client, db, accounts):
    a = _login(client, PHONE_A)
    request_id = _create_request(client, a, _create_patient(client, a))
    donor_id = _create_donor(client)
    match_id = _create_match(db, request_id, donor_id)

    response = client.get("/donors/me/history", headers=_login(client, PHONE_DONOR))
    assert response.status_code == 200
    [item] = response.json()
    assert item["match_id"] == match_id
    assert item["hospital_name"] == "Hospital A"
    assert item["urgency"] == "urgent"
    assert item["status"] == "suggested"
    # Nothing about the patient is exposed to the donor.
    assert not any("patient" in key for key in item)


def test_history_is_empty_for_new_donor(client):
    _create_donor(client)
    response = client.get("/donors/me/history", headers=_login(client, PHONE_DONOR))
    assert response.status_code == 200
    assert response.json() == []


def test_hospital_cannot_read_donor_history(client, accounts):
    response = client.get("/donors/me/history", headers=_login(client, PHONE_B))
    assert response.status_code == 403
