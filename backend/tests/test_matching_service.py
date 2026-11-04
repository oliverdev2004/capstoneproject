"""Tests for the ORM-to-spec conversion layer in app.services.matching_service.

Database tests run inside a transaction that is rolled back afterwards, so nothing
they insert persists.
"""

import dataclasses
import uuid
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.enums import BloodType, RequestStatus, Urgency
from app.database import Base, engine
from app.matching.types import DonorSpec, PatientSpec
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.enums import UserRole
from app.models.hospital import Hospital
from app.models.patient import Patient
from app.models.user import User
from app.services.matching_service import (
    load_open_requests,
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
