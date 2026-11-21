"""Super admin donor list, summary and contact endpoints.

Reuses the rolled-back session and helpers from test_permissions and test_admin, so
nothing is written. The database may already hold seed donors, so the list tests
search for a name prefix only the donors made here use, and the summary tests compare
against counts taken from the same database.
"""

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import event, select

from app.core.enums import BloodType, MatchStatus, RequestStatus, Urgency, UserRole
from app.database import engine
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.patient import Patient
from app.models.user import User
from app.services.eligibility import COOLDOWN_DAYS, EligibilityStatus, check_eligibility
from tests.test_admin import admin, admin_headers  # noqa: F401  (fixtures are used by name)
from tests.test_permissions import (  # noqa: F401  (fixtures are used by name)
    PASSWORD,
    PHONE_A,
    PHONE_DONOR,
    _create_donor,
    _login,
    accounts,
    client,
    db,
)

TODAY = date.today()
PREFIX = "Zzadmintest"  # no real or seed donor has this in their name
ADULT = TODAY.replace(year=TODAY.year - 30)


def _years_ago(years: int) -> date:
    try:
        return TODAY.replace(year=TODAY.year - years)
    except ValueError:
        return TODAY.replace(year=TODAY.year - years, day=28)


_phone_counter = iter(range(300, 1000))


def make_donor(
    db,
    name: str,
    *,
    blood_type: BloodType = BloodType.O_POS,
    available: bool = True,
    date_of_birth: date = ADULT,
    weight_kg: int = 70,
    last_donated_on: date | None = None,
    lat: float = 33.9,
    lon: float = 35.5,
    active: bool = True,
) -> Donor:
    user = User(
        phone=f"00000{next(_phone_counter):03d}",
        password_hash="x",
        role=UserRole.DONOR,
        is_active=active,
    )
    db.add(user)
    db.flush()
    donor = Donor(
        user_id=user.id,
        full_name=f"{PREFIX} {name}",
        date_of_birth=date_of_birth,
        weight_kg=weight_kg,
        blood_type=blood_type,
        latitude=lat,
        longitude=lon,
        is_available=available,
        last_donated_on=last_donated_on,
    )
    db.add(donor)
    db.flush()
    return donor


def add_donations(db, donor: Donor, count: int, *, other_statuses=()) -> None:
    hospital = db.scalars(select(Hospital)).first()
    patient = Patient(hospital_id=hospital.id, full_name="Donations patient", blood_type=donor.blood_type)
    db.add(patient)
    db.flush()
    statuses = [MatchStatus.DONATED] * count + list(other_statuses)
    for status in statuses:
        request = BloodRequest(
            patient_id=patient.id, urgency=Urgency.ROUTINE, units=1, status=RequestStatus.OPEN
        )
        db.add(request)
        db.flush()
        db.add(Match(request_id=request.id, donor_id=donor.id, score=0.1, distance_km=1.0, status=status))
    db.flush()


def _list(client, headers, **params):
    params.setdefault("search", PREFIX)
    response = client.get("/admin/donors", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _names(body) -> list[str]:
    return [item["full_name"].removeprefix(f"{PREFIX} ") for item in body["items"]]


@pytest.fixture
def mixed(db, accounts):
    """Six donors covering every filter combination."""
    return {
        "anna": make_donor(db, "Anna", blood_type=BloodType.A_POS),
        "bob": make_donor(db, "bob", blood_type=BloodType.O_NEG, available=False),
        "cara": make_donor(
            db, "Cara", blood_type=BloodType.A_POS, last_donated_on=TODAY - timedelta(days=10)
        ),
        "dan": make_donor(db, "Dan", blood_type=BloodType.B_POS, weight_kg=45),
        "eve": make_donor(
            db, "Eve", blood_type=BloodType.AB_NEG, last_donated_on=TODAY - timedelta(days=COOLDOWN_DAYS)
        ),
        "finn": make_donor(db, "Finn", blood_type=BloodType.O_NEG, date_of_birth=_years_ago(17)),
    }


# --- who may call the donor endpoints ------------------------------------------------

def _donor_endpoints():
    some_id = uuid.uuid4()
    return ["/admin/donors", "/admin/donors/summary", f"/admin/donors/{some_id}/contact"]


def test_hospital_staff_get_403(client, admin):
    headers = _login(client, PHONE_A)
    for path in _donor_endpoints():
        assert client.get(path, headers=headers).status_code == 403, path


def test_donor_gets_403(client, admin):
    _create_donor(client)
    headers = _login(client, PHONE_DONOR)
    for path in _donor_endpoints():
        assert client.get(path, headers=headers).status_code == 403, path


def test_no_token_gets_401(client, admin):
    for path in _donor_endpoints():
        assert client.get(path).status_code == 401, path


# --- the list ------------------------------------------------------------------------

def test_list_sorts_by_name_ignoring_case(client, admin_headers, mixed):
    body = _list(client, admin_headers)
    assert body["total"] == 6
    assert _names(body) == ["Anna", "bob", "Cara", "Dan", "Eve", "Finn"]


def test_row_fields(client, db, admin_headers, mixed):
    add_donations(db, mixed["cara"], 2, other_statuses=[MatchStatus.CONTACTED, MatchStatus.DECLINED])
    rows = {item["full_name"].removeprefix(f"{PREFIX} "): item for item in _list(client, admin_headers)["items"]}

    anna = rows["Anna"]
    assert anna["id"] == str(mixed["anna"].id)
    assert anna["blood_type"] == "A+"
    assert anna["is_available"] is True
    assert anna["eligible"] is True and anna["eligibility_status"] == "eligible"
    assert anna["next_eligible_on"] is None and anna["last_donated_on"] is None
    assert anna["donation_count"] == 0
    assert anna["approx_latitude"] == 33.9 and anna["approx_longitude"] == 35.5
    assert anna["nearest_hospital"] is not None and anna["nearest_hospital_km"] >= 0
    assert anna["account_active"] is True
    assert anna["created_at"]

    cara = rows["Cara"]
    assert cara["eligible"] is False
    assert cara["eligibility_status"] == "temporarily_deferred"
    assert cara["last_donated_on"] == (TODAY - timedelta(days=10)).isoformat()
    assert cara["next_eligible_on"] == (TODAY - timedelta(days=10) + timedelta(days=COOLDOWN_DAYS)).isoformat()
    # Only matches marked donated count.
    assert cara["donation_count"] == 2

    # The wait ends today, so Eve may donate again.
    assert rows["Eve"]["eligible"] is True and rows["Eve"]["next_eligible_on"] is None
    assert rows["Dan"]["eligibility_status"] == "not_eligible"
    assert rows["Finn"]["eligibility_status"] == "not_eligible"


def test_location_is_rounded(client, db, admin_headers, accounts):
    make_donor(db, "Exact", lat=33.87654, lon=35.51234)
    item = _list(client, admin_headers)["items"][0]
    assert (item["approx_latitude"], item["approx_longitude"]) == (33.9, 35.5)


def test_nearest_hospital_is_the_closest(client, db, admin_headers, accounts):
    staff = User(phone="00000298", password_hash="x", role=UserRole.HOSPITAL_STAFF)
    db.add(staff)
    db.flush()
    db.add(
        Hospital(
            user_id=staff.id,
            name="Zz Far North Hospital",
            phone="00000299",
            address="Far away",
            latitude=60.0,
            longitude=10.0,
        )
    )
    db.flush()
    make_donor(db, "North", lat=60.01, lon=10.01)
    item = _list(client, admin_headers)["items"][0]
    assert item["nearest_hospital"] == "Zz Far North Hospital"
    assert item["nearest_hospital_km"] < 2


def test_suspended_account_shows_inactive(client, db, admin_headers, accounts):
    make_donor(db, "Inactive", active=False)
    assert _list(client, admin_headers)["items"][0]["account_active"] is False


def test_phone_is_never_in_the_list(client, db, admin_headers, mixed):
    phones = set(db.scalars(select(User.phone).where(User.role == UserRole.DONOR)))
    response = client.get("/admin/donors", params={"page_size": 100}, headers=admin_headers)
    assert response.status_code == 200
    for item in response.json()["items"]:
        assert "phone" not in item
    for phone in phones:
        assert phone not in response.text


# --- pagination ----------------------------------------------------------------------

def test_pagination(client, db, admin_headers, accounts):
    for i in range(7):
        make_donor(db, f"P{i}")

    first = _list(client, admin_headers, page=1, page_size=3)
    second = _list(client, admin_headers, page=2, page_size=3)
    third = _list(client, admin_headers, page=3, page_size=3)
    past_end = _list(client, admin_headers, page=4, page_size=3)

    assert [b["total"] for b in (first, second, third, past_end)] == [7, 7, 7, 7]
    assert _names(first) == ["P0", "P1", "P2"]
    assert _names(second) == ["P3", "P4", "P5"]
    assert _names(third) == ["P6"]
    assert past_end["items"] == []
    assert (second["page"], second["page_size"]) == (2, 3)


def test_page_size_defaults_to_25(client, db, admin_headers, accounts):
    for i in range(30):
        make_donor(db, f"D{i:02d}")
    body = _list(client, admin_headers)
    assert body["page_size"] == 25 and len(body["items"]) == 25 and body["total"] == 30


@pytest.mark.parametrize(
    "params",
    [{"page": 0}, {"page_size": 0}, {"page_size": 101}, {"blood_type": "Q+"}, {"available": "maybe"}],
)
def test_bad_parameters_are_422(client, admin_headers, params):
    assert client.get("/admin/donors", params=params, headers=admin_headers).status_code == 422


def test_page_size_100_is_allowed(client, admin_headers):
    assert client.get("/admin/donors", params={"page_size": 100}, headers=admin_headers).status_code == 200


def test_list_query_count_does_not_grow_with_the_page(client, db, admin_headers, accounts):
    """No query per donor: a page of 30 costs as many queries as a page of 2."""
    for i in range(30):
        donor = make_donor(db, f"Q{i:02d}", last_donated_on=TODAY - timedelta(days=i))
        if i % 3 == 0:
            add_donations(db, donor, 1)

    statements: list[str] = []

    def count(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", count)
    try:
        statements.clear()
        small = _list(client, admin_headers, page_size=2)
        small_count = len(statements)
        statements.clear()
        big = _list(client, admin_headers, page_size=30)
        big_count = len(statements)
    finally:
        event.remove(engine, "before_cursor_execute", count)

    assert len(small["items"]) == 2 and len(big["items"]) == 30
    assert sum(item["donation_count"] for item in big["items"]) == 10
    assert big_count == small_count


# --- filters and search --------------------------------------------------------------

def test_blood_type_filter(client, admin_headers, mixed):
    assert _names(_list(client, admin_headers, blood_type="A+")) == ["Anna", "Cara"]
    assert _names(_list(client, admin_headers, blood_type="O-")) == ["bob", "Finn"]
    assert _list(client, admin_headers, blood_type="AB+")["total"] == 0


def test_available_filter(client, admin_headers, mixed):
    assert _names(_list(client, admin_headers, available="false")) == ["bob"]
    assert _list(client, admin_headers, available="true")["total"] == 5


def test_eligible_filter(client, admin_headers, mixed):
    assert _names(_list(client, admin_headers, eligible="true")) == ["Anna", "Eve"]
    assert _names(_list(client, admin_headers, eligible="false")) == ["bob", "Cara", "Dan", "Finn"]


def test_filters_combine(client, admin_headers, mixed):
    body = _list(client, admin_headers, blood_type="A+", eligible="false")
    assert _names(body) == ["Cara"] and body["total"] == 1


def test_search_is_case_insensitive_and_partial(client, admin_headers, mixed):
    assert _names(_list(client, admin_headers, search="zzADMINtest ann")) == ["Anna"]
    assert _names(_list(client, admin_headers, search=f"  {PREFIX} BO  ")) == ["bob"]


def test_search_treats_wildcards_literally(client, db, admin_headers, accounts):
    make_donor(db, "100% Sure")
    make_donor(db, "Plain")
    assert _names(_list(client, admin_headers, search=f"{PREFIX} 100%")) == ["100% Sure"]
    assert _list(client, admin_headers, search=f"{PREFIX}_%")["total"] == 0


def test_eligible_filter_agrees_with_check_eligibility(client, db, admin_headers, accounts):
    """The SQL eligibility filter must give the same answer as the donor's own page,
    including the edges of each rule."""
    cases = [
        make_donor(db, "Age18", date_of_birth=_years_ago(18)),
        make_donor(db, "Age18Tomorrow", date_of_birth=_years_ago(18) + timedelta(days=1)),
        make_donor(db, "Age65", date_of_birth=_years_ago(66) + timedelta(days=1)),
        make_donor(db, "Age66", date_of_birth=_years_ago(66)),
        make_donor(db, "Weight50", weight_kg=50),
        make_donor(db, "Weight49", weight_kg=49),
        make_donor(db, "CooldownEndsToday", last_donated_on=TODAY - timedelta(days=COOLDOWN_DAYS)),
        make_donor(db, "CooldownEndsTomorrow", last_donated_on=TODAY - timedelta(days=COOLDOWN_DAYS - 1)),
        make_donor(db, "UnavailableAndCooling", available=False, last_donated_on=TODAY),
    ]
    expected = {
        d.full_name
        for d in cases
        if check_eligibility(d, today=TODAY).status is EligibilityStatus.ELIGIBLE
    }
    body = _list(client, admin_headers, eligible="true", page_size=100)
    assert {item["full_name"] for item in body["items"]} == expected
    assert {i["full_name"] for i in _list(client, admin_headers, page_size=100)["items"] if i["eligible"]} == expected

    # The cooldown date is shown even when the donor is also unavailable.
    row = _list(client, admin_headers, search=f"{PREFIX} UnavailableAndCooling")["items"][0]
    assert row["next_eligible_on"] == (TODAY + timedelta(days=COOLDOWN_DAYS)).isoformat()


# --- contact -------------------------------------------------------------------------

def test_contact_returns_the_phone(client, db, admin_headers, mixed):
    donor = mixed["anna"]
    phone = db.scalar(select(User.phone).where(User.id == donor.user_id))
    response = client.get(f"/admin/donors/{donor.id}/contact", headers=admin_headers)
    assert response.status_code == 200
    assert response.json() == {"phone": phone}


def test_contact_for_unknown_donor_is_404(client, admin_headers):
    response = client.get(f"/admin/donors/{uuid.uuid4()}/contact", headers=admin_headers)
    assert response.status_code == 404


# --- summary -------------------------------------------------------------------------

def _expected_summary(db):
    donors = db.scalars(select(Donor)).all()
    return {
        "total": len(donors),
        "available": sum(d.is_available for d in donors),
        "eligible": sum(
            check_eligibility(d, today=TODAY).status is EligibilityStatus.ELIGIBLE for d in donors
        ),
        "by_blood_type": [
            {"blood_type": t.value, "count": sum(d.blood_type == t for d in donors)} for t in BloodType
        ],
    }


def test_summary_matches_the_data(client, db, admin_headers, mixed):
    response = client.get("/admin/donors/summary", headers=admin_headers)
    assert response.status_code == 200
    assert response.json() == _expected_summary(db)


def test_summary_counts_new_donors(client, db, admin_headers, accounts):
    before = client.get("/admin/donors/summary", headers=admin_headers).json()
    make_donor(db, "S1", blood_type=BloodType.B_NEG)
    make_donor(db, "S2", blood_type=BloodType.B_NEG, available=False)
    make_donor(db, "S3", blood_type=BloodType.AB_POS, last_donated_on=TODAY)
    after = client.get("/admin/donors/summary", headers=admin_headers).json()

    assert after["total"] == before["total"] + 3
    assert after["available"] == before["available"] + 2
    assert after["eligible"] == before["eligible"] + 1
    counts = lambda s: {row["blood_type"]: row["count"] for row in s["by_blood_type"]}  # noqa: E731
    assert counts(after)["B-"] == counts(before)["B-"] + 2
    assert counts(after)["AB+"] == counts(before)["AB+"] + 1
    assert [row["blood_type"] for row in after["by_blood_type"]] == [t.value for t in BloodType]
    # The list's total agrees with the summary.
    assert client.get("/admin/donors", headers=admin_headers).json()["total"] == after["total"]
