"""Tests for the ORM-to-spec conversion layer in app.services.matching_service.

Database tests run inside a transaction that is rolled back afterwards, so nothing
they insert persists.
"""

import dataclasses
import math
import uuid
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import delete, event, func, select
from sqlalchemy.orm import Session

from app.core.enums import BloodType, MatchStatus, RequestStatus, Urgency
from app.database import Base, SessionLocal, engine
from app.matching.distance import EARTH_RADIUS_KM
from app.matching.types import DonorSpec, PatientSpec
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.enums import UserRole
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.patient import Patient
from app.models.user import User
from app.services.matching_service import (
    MatchingRun,
    load_open_requests,
    run_matching,
    to_donor_spec,
    to_patient_spec,
)

T0 = datetime(2026, 11, 1, 8, 0, tzinfo=timezone.utc)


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


def new_user(role: UserRole) -> User:
    return User(phone=f"t{uuid.uuid4().hex[:15]}", password_hash="unused", role=role)


def make_hospital(db: Session, *, lat: float = 33.8938, lon: float = 35.5018) -> Hospital:
    """Insert (flush, not commit) a hospital at the given coordinates."""
    user = new_user(UserRole.HOSPITAL_STAFF)
    db.add(user)
    db.flush()
    hospital = Hospital(
        user_id=user.id,
        name="Test Hospital",
        phone="01000000",
        address="Test Street",
        latitude=lat,
        longitude=lon,
    )
    db.add(hospital)
    db.flush()
    return hospital


def make_request(
    db: Session,
    hospital: Hospital,
    *,
    blood_type: BloodType = BloodType.A_POS,
    urgency: Urgency = Urgency.URGENT,
    status: RequestStatus = RequestStatus.OPEN,
    units: int = 1,
    created_at: datetime = T0,
) -> BloodRequest:
    """Insert (flush, not commit) a request for a new patient at hospital.

    created_at is set explicitly because now() is fixed for the whole transaction.
    """
    patient = Patient(hospital=hospital, full_name="Test Patient", blood_type=blood_type)
    request = BloodRequest(
        patient=patient,
        urgency=urgency,
        status=status,
        units=units,
        created_at=created_at,
    )
    db.add(request)
    db.flush()
    return request


def ids(requests: list[BloodRequest]) -> list[uuid.UUID]:
    return [r.id for r in requests]


def assert_plain(spec: Any) -> None:
    """Assert no field of spec is an ORM object."""
    for field in dataclasses.fields(spec):
        assert not isinstance(getattr(spec, field.name), Base)


# --- to_donor_spec ------------------------------------------------------------------


def make_donor(last_donated_on: date | None) -> Donor:
    return Donor(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        full_name="Spec Donor",
        date_of_birth=date(1990, 1, 1),
        weight_kg=70,
        blood_type=BloodType.B_NEG,
        latitude=33.9,
        longitude=35.5,
        is_available=True,
        last_donated_on=last_donated_on,
    )


def test_to_donor_spec_copies_every_field() -> None:
    donor = make_donor(date(2026, 8, 1))
    assert to_donor_spec(donor) == DonorSpec(
        donor_id=donor.id,
        blood_type=BloodType.B_NEG,
        lat=33.9,
        lon=35.5,
        last_donation=date(2026, 8, 1),
    )


def test_to_donor_spec_never_donated() -> None:
    spec = to_donor_spec(make_donor(None))
    assert spec.last_donation is None
    assert_plain(spec)


# --- to_patient_spec ----------------------------------------------------------------


def make_in_memory_request(hospital_lat: float | None) -> BloodRequest:
    hospital = Hospital(id=uuid.uuid4(), latitude=hospital_lat, longitude=35.5)
    patient = Patient(hospital=hospital, blood_type=BloodType.AB_NEG)
    return BloodRequest(
        id=uuid.uuid4(), patient=patient, urgency=Urgency.CRITICAL, units=3
    )


def test_to_patient_spec_reads_patient_and_hospital() -> None:
    request = make_in_memory_request(hospital_lat=34.1)
    assert to_patient_spec(request) == PatientSpec(
        request_id=request.id,
        blood_type=BloodType.AB_NEG,
        urgency=Urgency.CRITICAL,
        units_needed=3,
        hospital_lat=34.1,
        hospital_lon=35.5,
    )


def test_to_patient_spec_rejects_hospital_without_coordinates() -> None:
    request = make_in_memory_request(hospital_lat=None)
    with pytest.raises(ValueError, match=str(request.id)):
        to_patient_spec(request)


def test_to_patient_spec_rejects_missing_patient() -> None:
    request = BloodRequest(id=uuid.uuid4(), urgency=Urgency.ROUTINE, units=1)
    with pytest.raises(ValueError, match=str(request.id)):
        to_patient_spec(request)


def test_specs_readable_after_session_closed(db: Session) -> None:
    hospital = make_hospital(db, lat=33.5, lon=35.4)
    request = make_request(db, hospital, blood_type=BloodType.O_NEG, units=2)
    donor = Donor(
        user=new_user(UserRole.DONOR),
        full_name="Closed Session Donor",
        date_of_birth=date(1990, 1, 1),
        weight_kg=70,
        blood_type=BloodType.O_POS,
        latitude=33.6,
        longitude=35.6,
        is_available=True,
        last_donated_on=None,
    )
    db.add(donor)
    db.flush()
    request_id, donor_id = request.id, donor.id
    db.expunge_all()

    [loaded] = load_open_requests(db, request_ids=[request_id])
    patient_spec = to_patient_spec(loaded)
    donor_spec = to_donor_spec(db.get(Donor, donor_id))
    db.close()

    assert patient_spec == PatientSpec(
        request_id=request_id,
        blood_type=BloodType.O_NEG,
        urgency=Urgency.URGENT,
        units_needed=2,
        hospital_lat=33.5,
        hospital_lon=35.4,
    )
    assert donor_spec == DonorSpec(donor_id, BloodType.O_POS, 33.6, 35.6, None)
    assert_plain(patient_spec)
    assert_plain(donor_spec)


# --- load_open_requests -------------------------------------------------------------


def test_returns_only_open_requests(db: Session) -> None:
    hospital = make_hospital(db)
    open_request = make_request(db, hospital)
    make_request(db, hospital, status=RequestStatus.FULFILLED)
    make_request(db, hospital, status=RequestStatus.CANCELLED)

    assert ids(load_open_requests(db, hospital_id=hospital.id)) == [open_request.id]


def test_orders_by_urgency_then_age(db: Session) -> None:
    hospital = make_hospital(db)
    hour = timedelta(hours=1)
    routine_old = make_request(db, hospital, urgency=Urgency.ROUTINE, created_at=T0)
    urgent_new = make_request(db, hospital, urgency=Urgency.URGENT, created_at=T0 + 3 * hour)
    critical_new = make_request(
        db, hospital, urgency=Urgency.CRITICAL, created_at=T0 + 2 * hour
    )
    urgent_old = make_request(db, hospital, urgency=Urgency.URGENT, created_at=T0 + hour)
    critical_old = make_request(db, hospital, urgency=Urgency.CRITICAL, created_at=T0)

    assert ids(load_open_requests(db, hospital_id=hospital.id)) == ids(
        [critical_old, critical_new, urgent_old, urgent_new, routine_old]
    )


def test_hospital_filter_excludes_other_hospitals(db: Session) -> None:
    mine, other = make_hospital(db), make_hospital(db)
    my_request = make_request(db, mine)
    make_request(db, other)

    assert ids(load_open_requests(db, hospital_id=mine.id)) == [my_request.id]


def test_request_ids_filter(db: Session) -> None:
    hospital = make_hospital(db)
    wanted = [make_request(db, hospital) for _ in range(2)]
    make_request(db, hospital)

    result = load_open_requests(db, request_ids=[r.id for r in wanted])
    assert set(ids(result)) == {r.id for r in wanted}


def test_hospital_and_request_ids_filters_combine(db: Session) -> None:
    mine, other = make_hospital(db), make_hospital(db)
    my_request = make_request(db, mine)
    other_request = make_request(db, other)

    result = load_open_requests(
        db, hospital_id=mine.id, request_ids=[my_request.id, other_request.id]
    )
    assert ids(result) == [my_request.id]


def test_no_filters_returns_open_requests_across_hospitals(db: Session) -> None:
    first, second = make_hospital(db), make_hospital(db)
    created = {make_request(db, first).id, make_request(db, second).id}
    closed = make_request(db, first, status=RequestStatus.FULFILLED)

    result = set(ids(load_open_requests(db)))
    assert created <= result
    assert closed.id not in result


def test_load_and_convert_issue_a_single_query(db: Session) -> None:
    hospitals = [make_hospital(db), make_hospital(db)]
    request_ids = [make_request(db, h).id for h in hospitals for _ in range(3)]
    db.expunge_all()  # force everything to come from the database

    statements: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *args: Any) -> None:
        statements.append(statement)

    connection = db.connection()
    event.listen(connection, "before_cursor_execute", record)
    try:
        requests = load_open_requests(db, request_ids=request_ids)
        specs = [to_patient_spec(r) for r in requests]
    finally:
        event.remove(connection, "before_cursor_execute", record)

    assert len(specs) == len(request_ids)
    assert len(statements) == 1, statements


# --- run_matching -------------------------------------------------------------------

# Open ocean, far from seed data in Lebanon, so seed donors and requests never join in.
SITE_A = (-30.0, -140.0)
SITE_B = (-30.0, -135.0)  # about 480 km east of SITE_A
TODAY = date(2026, 11, 4)
KM_PER_DEGREE_LAT = EARTH_RADIUS_KM * math.pi / 180


def north_of(site: tuple[float, float], km: float) -> tuple[float, float]:
    """The point km due north of site (exact for haversine distance)."""
    return site[0] + km / KM_PER_DEGREE_LAT, site[1]


def make_donor_at(
    db: Session,
    site: tuple[float, float],
    km: float,
    *,
    blood_type: BloodType = BloodType.A_POS,
) -> Donor:
    """Insert (flush, not commit) an otherwise-eligible donor km north of site."""
    lat, lon = north_of(site, km)
    donor = Donor(
        user=new_user(UserRole.DONOR),
        full_name="Run Donor",
        date_of_birth=date(1990, 1, 1),
        weight_kg=70,
        blood_type=blood_type,
        latitude=lat,
        longitude=lon,
        is_available=True,
        last_donated_on=None,
    )
    db.add(donor)
    db.flush()
    return donor


def make_match(
    db: Session, request: BloodRequest, donor: Donor, status: MatchStatus
) -> Match:
    """Insert (flush, not commit) a pre-existing match with the given status."""
    match = Match(
        request_id=request.id, donor_id=donor.id, status=status, score=0.0, distance_km=0.0
    )
    db.add(match)
    db.flush()
    return match


def matches_for(db: Session, request: BloodRequest) -> list[Match]:
    return list(db.scalars(select(Match).where(Match.request_id == request.id)).all())


def run_at(db: Session, hospital: Hospital) -> MatchingRun:
    return run_matching(db, hospital_id=hospital.id, today=TODAY)


def test_no_open_requests_returns_empty_run(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    make_request(db, hospital, status=RequestStatus.FULFILLED)

    assert run_at(db, hospital) == MatchingRun([], (), 0.0, 0, 0)


def test_single_patient_single_donor(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    request = make_request(db, hospital, blood_type=BloodType.A_POS)
    donor = make_donor_at(db, SITE_A, 10.0)

    run = run_at(db, hospital)

    [match] = run.matches
    assert match.id is not None
    assert (match.request_id, match.donor_id) == (request.id, donor.id)
    assert match.status is MatchStatus.SUGGESTED
    assert match.distance_km == pytest.approx(10.0, abs=0.01)
    assert match.score == pytest.approx(0.5 * 10.0 / 50.0)
    assert run.unmatched_request_ids == ()
    assert run.total_cost == pytest.approx(match.score)
    assert [m.id for m in matches_for(db, request)] == [match.id]


def test_three_units_three_donors(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    request = make_request(db, hospital, units=3)
    donors = {make_donor_at(db, SITE_A, km).id for km in (5.0, 10.0, 15.0)}

    run = run_at(db, hospital)

    assert len(run.matches) == 3
    assert {m.donor_id for m in run.matches} == donors
    assert {m.request_id for m in run.matches} == {request.id}
    assert run.unmatched_request_ids == ()


def test_three_units_two_donors_leaves_one_unmatched(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    request = make_request(db, hospital, units=3, urgency=Urgency.URGENT)
    for km in (5.0, 10.0):
        make_donor_at(db, SITE_A, km)

    run = run_at(db, hospital)

    assert len(run.matches) == 2
    assert len({m.donor_id for m in run.matches}) == 2
    assert run.unmatched_request_ids == (request.id,)
    assert run.total_cost == pytest.approx(sum(m.score for m in run.matches) + 50.0)


def test_critical_patient_wins_contested_donor(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    routine = make_request(db, hospital, urgency=Urgency.ROUTINE, created_at=T0)
    critical = make_request(
        db, hospital, urgency=Urgency.CRITICAL, created_at=T0 + timedelta(hours=1)
    )
    donor = make_donor_at(db, SITE_A, 5.0)

    run = run_at(db, hospital)

    assert [(m.request_id, m.donor_id) for m in run.matches] == [(critical.id, donor.id)]
    assert run.unmatched_request_ids == (routine.id,)


def test_incompatible_donor_never_matched(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    request = make_request(db, hospital, blood_type=BloodType.O_NEG)
    make_donor_at(db, SITE_A, 1.0, blood_type=BloodType.A_POS)

    run = run_at(db, hospital)

    assert run.matches == []
    assert run.unmatched_request_ids == (request.id,)


@pytest.mark.parametrize("km", [50.5, 60.0])
def test_donor_beyond_radius_never_matched(db: Session, km: float) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    request = make_request(db, hospital)
    make_donor_at(db, SITE_A, km)

    run = run_at(db, hospital)

    assert run.matches == []
    assert run.unmatched_request_ids == (request.id,)


def test_rerun_replaces_suggestions(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    request = make_request(db, hospital, units=2)
    for km in (5.0, 10.0):
        make_donor_at(db, SITE_A, km)

    first = {m.id for m in run_at(db, hospital).matches}
    second = {m.id for m in run_at(db, hospital).matches}

    assert len(first) == len(second) == 2
    assert first.isdisjoint(second)
    assert {m.id for m in matches_for(db, request)} == second


def test_contacted_match_survives_and_donor_is_withheld(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    first = make_request(db, hospital, created_at=T0)
    second = make_request(db, hospital, created_at=T0 + timedelta(hours=1))
    donor = make_donor_at(db, SITE_A, 5.0)
    contacted = make_match(db, first, donor, MatchStatus.CONTACTED)

    run = run_at(db, hospital)

    assert run.matches == []
    assert run.candidate_count == 0
    # first's only unit is covered by the contacted donor, so it is skipped rather than
    # reported as unmatched.
    assert run.unmatched_request_ids == (second.id,)
    assert [(m.id, m.status) for m in matches_for(db, first)] == [
        (contacted.id, MatchStatus.CONTACTED)
    ]
    assert matches_for(db, second) == []


def test_declined_match_survives_and_pair_is_not_resuggested(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    request = make_request(db, hospital)
    declined_donor = make_donor_at(db, SITE_A, 1.0)  # closest, so preferred if allowed
    other_donor = make_donor_at(db, SITE_A, 20.0)
    declined = make_match(db, request, declined_donor, MatchStatus.DECLINED)

    run = run_at(db, hospital)

    assert [m.donor_id for m in run.matches] == [other_donor.id]
    statuses = {(m.id, m.donor_id, m.status) for m in matches_for(db, request)}
    assert (declined.id, declined_donor.id, MatchStatus.DECLINED) in statuses
    assert len(statuses) == 2


def test_declined_donor_remains_available_to_other_requests(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    declined_request = make_request(db, hospital, created_at=T0)
    other_request = make_request(db, hospital, created_at=T0 + timedelta(hours=1))
    donor = make_donor_at(db, SITE_A, 1.0)
    make_match(db, declined_request, donor, MatchStatus.DECLINED)

    run = run_at(db, hospital)

    assert [(m.request_id, m.donor_id) for m in run.matches] == [
        (other_request.id, donor.id)
    ]
    assert run.unmatched_request_ids == (declined_request.id,)


def suggested_for(db: Session, request: BloodRequest) -> list[Match]:
    return [m for m in matches_for(db, request) if m.status is MatchStatus.SUGGESTED]


def test_contacted_donor_reduces_units_still_needed(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    request = make_request(db, hospital, units=2)
    contacted_donor = make_donor_at(db, SITE_A, 1.0)  # closest, so preferred if allowed
    for km in (5.0, 10.0, 15.0):
        make_donor_at(db, SITE_A, km)
    make_match(db, request, contacted_donor, MatchStatus.CONTACTED)

    run = run_at(db, hospital)

    assert run.patient_unit_count == 1
    [new] = run.matches
    assert new.donor_id != contacted_donor.id
    assert [m.id for m in suggested_for(db, request)] == [new.id]
    assert run.unmatched_request_ids == ()


def test_fully_contacted_request_gets_no_suggestions(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    request = make_request(db, hospital, units=2)
    for km in (1.0, 2.0):
        make_match(db, request, make_donor_at(db, SITE_A, km), MatchStatus.CONTACTED)
    # A suggestion left over from before both units were covered, and a free donor.
    make_match(db, request, make_donor_at(db, SITE_A, 3.0), MatchStatus.SUGGESTED)
    make_donor_at(db, SITE_A, 4.0)

    run = run_at(db, hospital)

    assert run == MatchingRun([], (), 0.0, 0, 0)
    assert suggested_for(db, request) == []
    assert [m.status for m in matches_for(db, request)] == [MatchStatus.CONTACTED] * 2


def test_request_covered_by_donation_is_skipped(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    covered = make_request(db, hospital, units=1, created_at=T0)
    other = make_request(db, hospital, units=1, created_at=T0 + timedelta(hours=1))
    make_match(db, covered, make_donor_at(db, SITE_A, 1.0), MatchStatus.DONATED)
    free_donor = make_donor_at(db, SITE_A, 2.0)

    run = run_at(db, hospital)

    # Only the other request is matched; the covered one is neither matched nor unmatched.
    assert run.patient_unit_count == 1
    assert [(m.request_id, m.donor_id) for m in run.matches] == [(other.id, free_donor.id)]
    assert run.unmatched_request_ids == ()
    assert suggested_for(db, covered) == []


def test_rerun_leaves_contacted_donated_and_declined_rows_unchanged(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    request = make_request(db, hospital, units=3)
    declined_donor = make_donor_at(db, SITE_A, 1.0)
    kept = [
        make_match(db, request, make_donor_at(db, SITE_A, 2.0), MatchStatus.CONTACTED),
        make_match(db, request, make_donor_at(db, SITE_A, 3.0), MatchStatus.DONATED),
        make_match(db, request, declined_donor, MatchStatus.DECLINED),
    ]
    stale = make_match(db, request, make_donor_at(db, SITE_A, 4.0), MatchStatus.SUGGESTED)
    make_donor_at(db, SITE_A, 5.0)

    def snapshot() -> set[tuple]:
        return {
            (m.id, m.donor_id, m.status, m.score, m.distance_km)
            for m in matches_for(db, request)
            if m.status is not MatchStatus.SUGGESTED
        }

    before = snapshot()
    assert len(before) == len(kept)

    run = run_at(db, hospital)

    db.expire_all()
    assert snapshot() == before
    # 3 units minus 1 contacted and 1 donated leaves 1, filled by someone new: not the
    # donor who declined, and the old suggestion was replaced, not kept.
    assert run.patient_unit_count == 1
    [new] = suggested_for(db, request)
    assert new.id != stale.id
    assert new.donor_id != declined_donor.id


def test_request_without_matches_keeps_full_units(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    untouched = make_request(db, hospital, units=3, created_at=T0)
    partly_covered = make_request(db, hospital, units=2, created_at=T0 + timedelta(hours=1))
    make_match(db, partly_covered, make_donor_at(db, SITE_A, 1.0), MatchStatus.CONTACTED)
    for km in (2.0, 3.0, 4.0, 5.0):
        make_donor_at(db, SITE_A, km)

    run = run_at(db, hospital)

    # 3 units for the untouched request plus the 1 still needed by the other.
    assert run.patient_unit_count == 4
    assert sum(m.request_id == untouched.id for m in run.matches) == 3
    assert sum(m.request_id == partly_covered.id for m in run.matches) == 1


def test_two_hospitals_draw_on_their_own_donors(db: Session) -> None:
    hospital_a = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    hospital_b = make_hospital(db, lat=SITE_B[0], lon=SITE_B[1])
    request_a = make_request(db, hospital_a)
    request_b = make_request(db, hospital_b)
    donor_a = make_donor_at(db, SITE_A, 5.0)
    donor_b = make_donor_at(db, SITE_B, 5.0)

    # No hospital_id, so requests from both locations go through one run. request_ids
    # only keeps unrelated open requests in the database out of the result.
    run = run_matching(db, request_ids=[request_a.id, request_b.id], today=TODAY)

    assert {(m.request_id, m.donor_id) for m in run.matches} == {
        (request_a.id, donor_a.id),
        (request_b.id, donor_b.id),
    }
    assert run.candidate_count == 2


def test_reports_matrix_dimensions(db: Session) -> None:
    hospital = make_hospital(db, lat=SITE_A[0], lon=SITE_A[1])
    make_request(db, hospital, units=2)
    make_request(db, hospital, units=3)
    for km in (2.0, 4.0, 6.0, 8.0):
        make_donor_at(db, SITE_A, km)
    make_donor_at(db, SITE_A, 80.0)  # out of range
    make_donor_at(db, SITE_A, 3.0, blood_type=BloodType.B_POS)  # incompatible

    run = run_at(db, hospital)

    assert (run.patient_unit_count, run.candidate_count) == (5, 4)
    assert len(run.matches) + len(run.unmatched_request_ids) == 5


def test_nothing_is_committed() -> None:
    """Uses a plain session, not the savepoint fixture, so a stray commit would stick."""
    session = SessionLocal()
    user_ids: list[uuid.UUID] = []
    try:
        hospital = make_hospital(session, lat=SITE_A[0], lon=SITE_A[1])
        request = make_request(session, hospital)
        donor = make_donor_at(session, SITE_A, 5.0)
        user_ids = [hospital.user_id, donor.user_id]

        run = run_matching(session, hospital_id=hospital.id, today=TODAY)
        match_ids = [m.id for m in run.matches]
        assert len(match_ids) == 1

        session.rollback()

        with SessionLocal() as fresh:
            assert fresh.scalar(
                select(func.count()).select_from(Match).where(Match.id.in_(match_ids))
            ) == 0
            assert fresh.get(BloodRequest, request.id) is None
    finally:
        session.rollback()
        # Only does anything if run_matching committed; the FKs cascade from users.
        if user_ids:
            session.execute(delete(User).where(User.id.in_(user_ids)))
            session.commit()
        session.close()
