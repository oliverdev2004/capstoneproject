"""End-to-end tests: realistic database rows, the real matching pipeline, real HTTP.

Each scenario asserts an outcome that a naive approach would get wrong. Everything
runs inside a transaction that is rolled back, so nothing persists.

Seed donors already live in Beirut, so every test first marks the pre-existing donors
unavailable inside its own transaction (undone by the rollback). The only eligible
donors are then the ones the test creates.

Run with -s to see the timing printed by the performance scenario.
"""

import random
import time
import uuid
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import pytest
from faker import Faker
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.enums import BloodType, MatchStatus, Urgency
from app.core.security import create_access_token
from app.database import engine, get_db
from app.main import app
from app.matching.compatibility import can_donate
from app.matching.cost import DEFAULT_WEIGHTS
from app.matching.distance import haversine_km
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.enums import UserRole
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.user import User
from app.services.eligibility import EligibilityStatus, check_eligibility
from app.services.matching_service import (
    load_open_requests,
    run_matching,
    to_patient_spec,
)
from seed import BLOOD_WEIGHTS
from tests.test_matching_service import make_hospital, make_request

RANDOM_SEED = 2026
TODAY = date.today()
T0 = datetime.now(timezone.utc) - timedelta(days=1)

AUB = (33.8988, 35.4836)
# Greater Beirut, all well inside the 50 km radius of AUB.
BEIRUT_LAT = (33.83, 33.93)
BEIRUT_LON = (35.47, 35.60)
# Towns 55-90 km from AUB: real donors in the national pool, beyond the radius.
DISTANT_TOWNS = [
    (34.436, 35.849),  # Tripoli
    (33.271, 35.203),  # Tyre
    (34.006, 36.211),  # Baalbek
    (33.378, 35.484),  # Nabatieh
    (34.543, 36.080),  # Halba
]
POOL_SIZE = 200
BEIRUT_SHARE = 120

# (blood type, urgency, units): several types, urgencies and unit counts.
POOL_REQUESTS = [
    (BloodType.A_POS, Urgency.CRITICAL, 3),
    (BloodType.O_POS, Urgency.CRITICAL, 2),
    (BloodType.O_NEG, Urgency.URGENT, 2),
    (BloodType.A_NEG, Urgency.URGENT, 2),
    (BloodType.B_POS, Urgency.ROUTINE, 1),
    (BloodType.AB_POS, Urgency.ROUTINE, 2),
]


@pytest.fixture
def db() -> Iterator[Session]:
    """Session in a rolled-back transaction, with pre-existing donors made unavailable."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        session.execute(update(Donor).values(is_available=False))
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


def auth_headers(db: Session, hospital: Hospital) -> dict[str, str]:
    """A real bearer token for the hospital's staff account."""
    user = db.get(User, hospital.user_id)
    token = create_access_token(subject=str(user.id), role=user.role.value)
    return {"Authorization": f"Bearer {token}"}


def add_donor(
    db: Session,
    tag: str,
    *,
    blood_type: BloodType,
    lat: float,
    lon: float,
    full_name: str = "E2E Donor",
    date_of_birth: date = date(1990, 1, 1),
    weight_kg: int = 70,
    is_available: bool = True,
    last_donated_on: date | None = None,
) -> Donor:
    """Add a donor with its own user; flushing is left to the caller."""
    donor = Donor(
        user=User(phone=f"e2e-{tag}", password_hash="unused", role=UserRole.DONOR),
        full_name=full_name,
        date_of_birth=date_of_birth,
        weight_kg=weight_kg,
        blood_type=blood_type,
        latitude=lat,
        longitude=lon,
        is_available=is_available,
        last_donated_on=last_donated_on,
    )
    db.add(donor)
    return donor


# --- Scenario 1: scarcity -----------------------------------------------------------


def naive_nearest_donor(
    requests: list[BloodRequest], donors: list[Donor]
) -> dict[uuid.UUID, Donor | None]:
    """Serve requests in queue order, each taking its nearest unused compatible donor."""
    used: set[uuid.UUID] = set()
    result: dict[uuid.UUID, Donor | None] = {}
    for request in requests:
        spec = to_patient_spec(request)
        hospital = (spec.hospital_lat, spec.hospital_lon)
        options = sorted(
            (
                d
                for d in donors
                if d.id not in used and can_donate(d.blood_type, spec.blood_type)
            ),
            key=lambda d: haversine_km(*hospital, d.latitude, d.longitude),
        )
        result[request.id] = options[0] if options else None
        if options:
            used.add(options[0].id)
    return result


def test_scarce_universal_donor_is_saved_for_the_patient_who_needs_it(db: Session) -> None:
    hospital = make_hospital(db, lat=AUB[0], lon=AUB[1])
    # Same urgency; the A-positive request is older, so a queue serves it first.
    a_pos_request = make_request(
        db, hospital, blood_type=BloodType.A_POS, urgency=Urgency.ROUTINE, created_at=T0
    )
    o_neg_request = make_request(
        db,
        hospital,
        blood_type=BloodType.O_NEG,
        urgency=Urgency.ROUTINE,
        created_at=T0 + timedelta(hours=1),
    )
    # About 0.5 km, 2.8 km and 0.9 km east of the hospital.
    o_neg_donor = add_donor(
        db, "s1-oneg", blood_type=BloodType.O_NEG, lat=AUB[0], lon=AUB[1] + 0.005
    )
    a_pos_donor = add_donor(
        db, "s1-apos", blood_type=BloodType.A_POS, lat=AUB[0], lon=AUB[1] + 0.03
    )
    b_pos_donor = add_donor(
        db, "s1-bpos", blood_type=BloodType.B_POS, lat=AUB[0], lon=AUB[1] + 0.01
    )
    db.flush()

    # The greedy baseline really does fail here: the A-positive patient is first in
    # the queue, takes the nearest compatible donor (O-negative), and the O-negative
    # patient, who can only receive O-negative, is left with nobody.
    requests = load_open_requests(db, hospital_id=hospital.id)
    naive = naive_nearest_donor(requests, [o_neg_donor, a_pos_donor, b_pos_donor])
    assert naive[a_pos_request.id] is o_neg_donor
    assert naive[o_neg_request.id] is None

    run = run_matching(db, hospital_id=hospital.id, today=TODAY)

    # The Hungarian algorithm minimises total cost over all assignments at once, so it
    # sees that spending the O-negative donor on the A-positive patient would leave
    # the O-negative patient unserved. A greedy, one-request-at-a-time approach cannot.
    assert {(m.request_id, m.donor_id) for m in run.matches} == {
        (a_pos_request.id, a_pos_donor.id),
        (o_neg_request.id, o_neg_donor.id),
    }
    assert run.unmatched_request_ids == ()


# --- Scenario 2: urgency ------------------------------------------------------------


def test_urgency_decides_who_goes_without(db: Session) -> None:
    hospital = make_hospital(db, lat=AUB[0], lon=AUB[1])
    # The routine request arrived first, so first-come-first-served would pick it.
    routine = make_request(
        db, hospital, blood_type=BloodType.A_POS, urgency=Urgency.ROUTINE, created_at=T0
    )
    critical = make_request(
        db,
        hospital,
        blood_type=BloodType.O_POS,
        urgency=Urgency.CRITICAL,
        created_at=T0 + timedelta(hours=1),
    )
    donor = add_donor(
        db, "s2-opos", blood_type=BloodType.O_POS, lat=AUB[0], lon=AUB[1] + 0.01
    )
    db.flush()

    run = run_matching(db, hospital_id=hospital.id, today=TODAY)

    assert [(m.request_id, m.donor_id) for m in run.matches] == [(critical.id, donor.id)]
    assert run.unmatched_request_ids == (routine.id,)


# --- Realistic pool used by scenarios 3-5 -------------------------------------------


@dataclass
class Pool:
    hospital: Hospital
    donors: list[Donor]
    requests: list[BloodRequest]

    @property
    def total_units(self) -> int:
        return sum(r.units for r in self.requests)


@pytest.fixture
def pool(db: Session) -> Pool:
    """A hospital at AUB, 200 donors across Lebanon and six open requests.

    Seeded RNG and Faker make the pool identical on every run.
    """
    rng = random.Random(RANDOM_SEED)
    fake = Faker()
    fake.seed_instance(RANDOM_SEED)
    blood_types, weights = list(BLOOD_WEIGHTS), list(BLOOD_WEIGHTS.values())

    hospital = make_hospital(db, lat=AUB[0], lon=AUB[1])
    donors: list[Donor] = []
    for i in range(POOL_SIZE):
        if i < BEIRUT_SHARE:
            lat, lon = rng.uniform(*BEIRUT_LAT), rng.uniform(*BEIRUT_LON)
        else:
            town_lat, town_lon = rng.choice(DISTANT_TOWNS)
            lat = town_lat + rng.uniform(-0.03, 0.03)
            lon = town_lon + rng.uniform(-0.03, 0.03)

        roll = rng.random()
        if roll < 0.3:
            last_donated = TODAY - timedelta(days=rng.randint(0, 55))  # inside cooldown
        elif roll < 0.6:
            last_donated = TODAY - timedelta(days=rng.randint(56, 365))
        else:
            last_donated = None

        donors.append(
            add_donor(
                db,
                f"pool-{i:03d}",
                blood_type=rng.choices(blood_types, weights)[0],
                lat=lat,
                lon=lon,
                full_name=fake.name(),
                # Ages 16-70 and weights 45-110 kg, so a few fail eligibility.
                date_of_birth=TODAY - timedelta(days=rng.randint(16 * 365, 70 * 365)),
                weight_kg=rng.randint(45, 110),
                is_available=rng.random() < 0.85,
                last_donated_on=last_donated,
            )
        )

    requests = [
        make_request(
            db,
            hospital,
            blood_type=blood_type,
            urgency=urgency,
            units=units,
            created_at=T0 + timedelta(minutes=i),
        )
        for i, (blood_type, urgency, units) in enumerate(POOL_REQUESTS)
    ]
    db.flush()
    return Pool(hospital=hospital, donors=donors, requests=requests)


# --- Scenario 3: realistic pool invariants ------------------------------------------


def test_realistic_pool_satisfies_every_constraint(db: Session, pool: Pool) -> None:
    run = run_matching(db, hospital_id=pool.hospital.id, today=TODAY)

    donors_by_id = {d.id: d for d in pool.donors}
    patient_type = {r.id: r.patient.blood_type for r in pool.requests}
    radius = DEFAULT_WEIGHTS.max_radius_km

    assert run.matches, "expected at least some matches from a 200-donor pool"
    for match in run.matches:
        donor = donors_by_id[match.donor_id]
        assert can_donate(donor.blood_type, patient_type[match.request_id])
        assert check_eligibility(donor, today=TODAY).status is EligibilityStatus.ELIGIBLE
        assert haversine_km(*AUB, donor.latitude, donor.longitude) <= radius

    donor_use = Counter(m.donor_id for m in run.matches)
    assert max(donor_use.values()) == 1

    assert len(run.matches) + len(run.unmatched_request_ids) == pool.total_units
    assert run.patient_unit_count == pool.total_units

    # The database filter removes distant, unavailable, cooling-down and otherwise
    # ineligible donors before the solver sees them.
    assert run.candidate_count < POOL_SIZE / 2


# --- Scenario 4: full HTTP path -----------------------------------------------------


def test_http_run_then_suggestions_reflect_database(
    client: TestClient, db: Session, pool: Pool
) -> None:
    headers = auth_headers(db, pool.hospital)

    response = client.post("/matching/run", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["matched_units"] > 0

    for request in pool.requests:
        response = client.get(f"/requests/{request.id}/suggestions", headers=headers)
        assert response.status_code == 200, response.text
        body = response.json()

        rows = db.execute(
            select(Match, Donor, User.phone)
            .join(Donor, Match.donor_id == Donor.id)
            .join(User, Donor.user_id == User.id)
            .where(Match.request_id == request.id, Match.status == MatchStatus.SUGGESTED)
        ).all()
        expected = {
            str(match.id): (str(donor.id), donor.full_name, phone, match.score)
            for match, donor, phone in rows
        }
        got = {
            s["match_id"]: (s["donor_id"], s["full_name"], s["phone"], s["score"])
            for s in body["suggestions"]
        }
        assert got == expected

        scores = [s["score"] for s in body["suggestions"]]
        assert scores == sorted(scores)
        assert body["units_matched"] == len(rows) <= request.units
        assert all(s["full_name"] and s["phone"] for s in body["suggestions"])


# --- Scenario 5: performance --------------------------------------------------------


def test_http_run_is_fast_enough_for_a_web_request(
    client: TestClient, db: Session, pool: Pool
) -> None:
    headers = auth_headers(db, pool.hospital)

    started = time.perf_counter()
    response = client.post("/matching/run", headers=headers)
    elapsed = time.perf_counter() - started

    assert response.status_code == 200, response.text
    body = response.json()
    print(
        f"\nPOST /matching/run: {elapsed * 1000:.0f} ms for a "
        f"{body['patient_unit_count']} x {body['candidate_count']} matrix "
        f"(pool of {POOL_SIZE} donors)"
    )
    # The Hungarian solver is cubic in the larger matrix dimension, which is the
    # candidate count here. That is why the database filter matters: halving the
    # candidates cuts the solver's work roughly eightfold.
    assert elapsed < 2.0
