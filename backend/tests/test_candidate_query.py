"""Tests for candidate selection in app.services.matching_service.

Database tests run inside a transaction that is rolled back afterwards, so nothing
they insert persists. They place donors around a point in the South Pacific so seed
data (which is in Lebanon) cannot fall inside the search radius.
"""

import math
import uuid
from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.enums import BloodType, Urgency
from app.database import engine
from app.matching.distance import EARTH_RADIUS_KM, haversine_km
from app.matching.types import PatientSpec
from app.models.donor import Donor
from app.models.enums import UserRole
from app.models.user import User
from app.services.eligibility import (
    COOLDOWN_DAYS,
    MAX_AGE_YEARS,
    MIN_AGE_YEARS,
    MIN_WEIGHT_KG,
    is_eligible,
)
from app.services.matching_service import (
    bounding_box,
    find_candidate_donors,
    required_donor_types,
)

BEIRUT = (33.8938, 35.5018)
RADIUS_KM = 50.0
REMOTE = (-30.0, -140.0)  # open ocean, nowhere near seed data
TODAY = date(2026, 11, 4)


def patient(blood_type: BloodType) -> PatientSpec:
    return PatientSpec(
        request_id=uuid.uuid4(),
        blood_type=blood_type,
        urgency=Urgency.URGENT,
        units_needed=1,
        hospital_lat=BEIRUT[0],
        hospital_lon=BEIRUT[1],
    )


def destination(lat: float, lon: float, bearing_deg: float, km: float) -> tuple[float, float]:
    """Point reached travelling km along a great circle from (lat, lon) at bearing."""
    phi1, lam1, theta = map(math.radians, (lat, lon, bearing_deg))
    delta = km / EARTH_RADIUS_KM
    phi2 = math.asin(
        math.sin(phi1) * math.cos(delta)
        + math.cos(phi1) * math.sin(delta) * math.cos(theta)
    )
    lam2 = lam1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(phi1),
        math.cos(delta) - math.sin(phi1) * math.sin(phi2),
    )
    return math.degrees(phi2), math.degrees(lam2)


def in_box(box: tuple[float, float, float, float], lat: float, lon: float) -> bool:
    min_lat, max_lat, min_lon, max_lon = box
    return min_lat <= lat <= max_lat and min_lon <= lon <= max_lon


# --- required_donor_types -----------------------------------------------------------


def test_single_a_pos_patient_yields_four_types() -> None:
    assert required_donor_types([patient(BloodType.A_POS)]) == {
        BloodType.O_NEG,
        BloodType.O_POS,
        BloodType.A_NEG,
        BloodType.A_POS,
    }


def test_several_patients_yield_union() -> None:
    patients = [patient(BloodType.A_NEG), patient(BloodType.B_NEG), patient(BloodType.O_POS)]
    assert required_donor_types(patients) == {
        BloodType.O_NEG,
        BloodType.A_NEG,
        BloodType.B_NEG,
        BloodType.O_POS,
    }


def test_no_patients_yield_empty_set() -> None:
    assert required_donor_types([]) == set()


# --- bounding_box -------------------------------------------------------------------


def test_box_contains_points_inside_circle() -> None:
    box = bounding_box(*BEIRUT, RADIUS_KM)
    for bearing in range(0, 360, 15):
        for km in (0.0, 10.0, 25.0, 49.0):
            assert in_box(box, *destination(*BEIRUT, bearing, km))


def test_box_is_strict_superset_of_circle() -> None:
    box = bounding_box(*BEIRUT, RADIUS_KM)
    # Every point on the circle's edge is inside the box...
    for tenth_deg in range(0, 3600):
        assert in_box(box, *destination(*BEIRUT, tenth_deg / 10, RADIUS_KM))
    # ...but the box's corners are outside the circle.
    min_lat, max_lat, min_lon, max_lon = box
    for lat in (min_lat, max_lat):
        for lon in (min_lon, max_lon):
            assert haversine_km(*BEIRUT, lat, lon) > RADIUS_KM


def test_box_is_symmetric_about_centre() -> None:
    min_lat, max_lat, min_lon, max_lon = bounding_box(*BEIRUT, RADIUS_KM)
    assert BEIRUT[0] - min_lat == pytest.approx(max_lat - BEIRUT[0])
    assert BEIRUT[1] - min_lon == pytest.approx(max_lon - BEIRUT[1])


def test_longitude_spans_more_degrees_than_latitude() -> None:
    min_lat, max_lat, min_lon, max_lon = bounding_box(*BEIRUT, RADIUS_KM)
    assert max_lon - min_lon > max_lat - min_lat


@pytest.mark.parametrize("lat", [89.9, 90.0, -89.9, -90.0])
def test_near_polar_latitude_uses_full_longitude_range(lat: float) -> None:
    _, _, min_lon, max_lon = bounding_box(lat, 10.0, RADIUS_KM)
    assert (min_lon, max_lon) == (-180.0, 180.0)


@pytest.mark.parametrize(
    "center",
    [BEIRUT, (89.9, 0.0), (-89.9, 0.0), (0.0, 179.9), (0.0, -179.9), (60.0, 180.0)],
)
@pytest.mark.parametrize("radius_km", [1.0, RADIUS_KM, 500.0, 5000.0])
def test_box_stays_within_valid_coordinates(
    center: tuple[float, float], radius_km: float
) -> None:
    min_lat, max_lat, min_lon, max_lon = bounding_box(*center, radius_km)
    assert -90.0 <= min_lat <= max_lat <= 90.0
    assert -180.0 <= min_lon <= max_lon <= 180.0


# --- find_candidate_donors ----------------------------------------------------------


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


def years_ago(years: int, *, today: date = TODAY, days: int = 0) -> date:
    """The date exactly `years` before today, shifted `days` later."""
    return today.replace(year=today.year - years) + timedelta(days=days)


def make_donor(
    db: Session,
    *,
    blood_type: BloodType = BloodType.O_NEG,
    lat: float = REMOTE[0],
    lon: float = REMOTE[1],
    date_of_birth: date = date(1995, 6, 15),
    weight_kg: int = 70,
    is_available: bool = True,
    last_donated_on: date | None = None,
) -> Donor:
    """Insert (flush, not commit) a donor who is a candidate unless overridden."""
    user = User(
        phone=f"t{uuid.uuid4().hex[:15]}",
        password_hash="unused",
        role=UserRole.DONOR,
    )
    donor = Donor(
        user=user,
        full_name="Candidate Test",
        date_of_birth=date_of_birth,
        weight_kg=weight_kg,
        blood_type=blood_type,
        latitude=lat,
        longitude=lon,
        is_available=is_available,
        last_donated_on=last_donated_on,
    )
    db.add(donor)
    db.flush()
    return donor


def search(db: Session, *, today: date = TODAY) -> list[Donor]:
    return find_candidate_donors(
        db,
        blood_types={BloodType.O_NEG, BloodType.O_POS},
        center_lat=REMOTE[0],
        center_lon=REMOTE[1],
        radius_km=RADIUS_KM,
        today=today,
    )


def test_only_the_eligible_donor_is_returned(db: Session) -> None:
    min_lat, max_lat, min_lon, max_lon = bounding_box(*REMOTE, RADIUS_KM)
    corner_lat = REMOTE[0] + 0.9 * (max_lat - REMOTE[0])
    corner_lon = REMOTE[1] + 0.9 * (max_lon - REMOTE[1])
    assert haversine_km(*REMOTE, corner_lat, corner_lon) > RADIUS_KM

    eligible = make_donor(db)
    make_donor(db, blood_type=BloodType.AB_POS)
    make_donor(db, is_available=False)
    make_donor(db, weight_kg=MIN_WEIGHT_KG - 1)
    make_donor(db, date_of_birth=years_ago(MIN_AGE_YEARS - 1))
    make_donor(db, date_of_birth=years_ago(MAX_AGE_YEARS + 5))
    make_donor(db, last_donated_on=TODAY - timedelta(days=COOLDOWN_DAYS - 1))
    make_donor(db, lat=corner_lat, lon=corner_lon)

    assert [d.id for d in search(db)] == [eligible.id]


def test_empty_blood_types_returns_nothing(db: Session) -> None:
    make_donor(db)
    result = find_candidate_donors(
        db,
        blood_types=set(),
        center_lat=REMOTE[0],
        center_lon=REMOTE[1],
        radius_km=RADIUS_KM,
        today=TODAY,
    )
    assert result == []


@pytest.mark.parametrize(
    ("today", "date_of_birth", "last_donated_on"),
    [
        (TODAY, years_ago(MIN_AGE_YEARS), None),
        (TODAY, years_ago(MIN_AGE_YEARS, days=1), None),
        (TODAY, years_ago(MAX_AGE_YEARS + 1, days=1), None),
        (TODAY, years_ago(MAX_AGE_YEARS + 1), None),
        (TODAY, date(1995, 6, 15), TODAY - timedelta(days=COOLDOWN_DAYS)),
        (TODAY, date(1995, 6, 15), TODAY - timedelta(days=COOLDOWN_DAYS - 1)),
        # 29 February birthdays and todays.
        (date(2026, 2, 28), date(2008, 2, 29), None),
        (date(2026, 3, 1), date(2008, 2, 29), None),
        (date(2028, 2, 29), date(2010, 2, 28), None),
        (date(2028, 2, 29), date(2010, 3, 1), None),
        (date(2028, 2, 29), date(1962, 2, 28), None),
        (date(2028, 2, 29), date(1962, 3, 1), None),
    ],
)
def test_sql_filters_agree_with_eligibility_at_boundaries(
    db: Session, today: date, date_of_birth: date, last_donated_on: date | None
) -> None:
    donor = make_donor(db, date_of_birth=date_of_birth, last_donated_on=last_donated_on)
    returned = donor in search(db, today=today)
    assert returned == is_eligible(donor, today=today)
