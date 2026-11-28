"""Connects the database to the matching engine: selects candidate donors, builds
and solves the cost matrix, and saves the result as SUGGESTED matches."""

import dataclasses
import math
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session, contains_eager, joinedload

from app.core.enums import BloodType, MatchStatus, RequestStatus, Urgency
from app.matching.compatibility import compatible_donors
from app.matching.cost import (
    DEFAULT_WEIGHTS,
    CostMatrix,
    CostWeights,
    build_cost_matrix,
    to_assignments,
)
from app.matching.distance import haversine_km
from app.matching.hungarian import solve_assignment
from app.matching.types import DonorSpec, PatientSpec
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.patient import Patient
from app.models.user import User
from app.services.eligibility import (
    COOLDOWN_DAYS,
    MAX_AGE_YEARS,
    MIN_AGE_YEARS,
    MIN_WEIGHT_KG,
)

KM_PER_DEGREE_LAT = 111.0
# Fractional padding on each half-width of the bounding box. Covers the gap between
# the flat km-per-degree approximation and true great-circle distance.
BOX_SAFETY_MARGIN = 0.01
# Below this cosine a degree of longitude is too short to bound meaningfully, so the
# box spans every longitude instead.
MIN_COS_LAT = 1e-6

# Explicit rank rather than ORDER BY on the column: the Postgres enum is declared
# ROUTINE, URGENT, CRITICAL, so its native sort order is the opposite of what we want.
URGENCY_RANK: dict[Urgency, int] = {
    Urgency.CRITICAL: 0,
    Urgency.URGENT: 1,
    Urgency.ROUTINE: 2,
}

# Matches that record a real commitment: the donor is unavailable to other requests
# while the request they are committed to is still open.
COMMITTED_STATUSES = (MatchStatus.CONTACTED, MatchStatus.DONATED)


@dataclass(frozen=True)
class MatchingRun:
    """Outcome of one run_matching call (unmatched_request_ids has one entry per unfilled unit)."""

    matches: list[Match]
    unmatched_request_ids: tuple[UUID, ...]
    total_cost: float
    candidate_count: int
    patient_unit_count: int


def required_donor_types(patients: Iterable[PatientSpec]) -> set[BloodType]:
    """Return every donor blood type that can give to at least one of patients."""
    types: set[BloodType] = set()
    for patient in patients:
        types |= compatible_donors(patient.blood_type)
    return types


def bounding_box(
    center_lat: float, center_lon: float, radius_km: float
) -> tuple[float, float, float, float]:
    """Return (min_lat, max_lat, min_lon, max_lon) of a box that contains the circle."""
    padded_km = radius_km * (1 + BOX_SAFETY_MARGIN)
    d_lat = padded_km / KM_PER_DEGREE_LAT
    min_lat = max(center_lat - d_lat, -90.0)
    max_lat = min(center_lat + d_lat, 90.0)

    # A degree of longitude is shortest at the box's most poleward edge, so using
    # that latitude rather than the centre's keeps the box a superset of the circle.
    poleward_lat = max(abs(min_lat), abs(max_lat))
    cos_lat = math.cos(math.radians(poleward_lat))
    if cos_lat < MIN_COS_LAT:
        return min_lat, max_lat, -180.0, 180.0

    d_lon = padded_km / (KM_PER_DEGREE_LAT * cos_lat)
    min_lon = center_lon - d_lon
    max_lon = center_lon + d_lon
    if min_lon < -180.0 or max_lon > 180.0:
        return min_lat, max_lat, -180.0, 180.0
    return min_lat, max_lat, min_lon, max_lon


def _latest_birth_date_for_age(today: date, years: int) -> date:
    """Latest date of birth at which someone is at least `years` old on today."""
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        return today.replace(year=today.year - years, day=28)


def find_candidate_donors(
    db: Session,
    *,
    blood_types: Collection[BloodType],
    center_lat: float,
    center_lon: float,
    radius_km: float,
    today: date | None = None,
) -> list[Donor]:
    """Return eligible, available donors of blood_types within radius_km of the centre."""
    if not blood_types:
        return []
    if today is None:
        today = date.today()

    # A lat/lon box narrows the query; exact distance is checked in Python.
    min_lat, max_lat, min_lon, max_lon = bounding_box(center_lat, center_lon, radius_km)

    # Age between MIN and MAX inclusive: at least MIN_AGE_YEARS old, and not yet
    # MAX_AGE_YEARS + 1.
    latest_dob = _latest_birth_date_for_age(today, MIN_AGE_YEARS)
    too_old_dob = _latest_birth_date_for_age(today, MAX_AGE_YEARS + 1)
    cooldown_cutoff = today - timedelta(days=COOLDOWN_DAYS)

    stmt = (
        select(Donor)
        .where(
            Donor.blood_type.in_(blood_types),
            Donor.is_available.is_(True),
            Donor.weight_kg >= MIN_WEIGHT_KG,
            Donor.date_of_birth <= latest_dob,
            Donor.date_of_birth > too_old_dob,
            (Donor.last_donated_on.is_(None)) | (Donor.last_donated_on <= cooldown_cutoff),
            Donor.latitude.between(min_lat, max_lat),
            Donor.longitude.between(min_lon, max_lon),
        )
        .order_by(Donor.id)
    )
    in_box = db.scalars(stmt).all()

    return [
        donor
        for donor in in_box
        if haversine_km(center_lat, center_lon, donor.latitude, donor.longitude)
        <= radius_km
    ]


def load_open_requests(
    db: Session,
    *,
    hospital_id: UUID | None = None,
    request_ids: Collection[UUID] | None = None,
) -> list[BloodRequest]:
    """Return open requests, most urgent first, skipping suspended hospitals.
    Optionally limited to one hospital and/or specific request ids."""
    active_hospital_ids = (
        select(Hospital.id).join(User, Hospital.user_id == User.id).where(User.is_active.is_(True))
    )
    stmt = (
        select(BloodRequest)
        .join(BloodRequest.patient)
        .options(contains_eager(BloodRequest.patient).joinedload(Patient.hospital))
        .where(
            BloodRequest.status == RequestStatus.OPEN,
            Patient.hospital_id.in_(active_hospital_ids),
        )
        .order_by(
            # Comparisons (not case(value=...)) so each enum goes through the column
            # type and is sent as the stored name.
            case(
                *((BloodRequest.urgency == u, rank) for u, rank in URGENCY_RANK.items())
            ),
            BloodRequest.created_at,
            BloodRequest.id,
        )
    )
    if hospital_id is not None:
        stmt = stmt.where(Patient.hospital_id == hospital_id)
    if request_ids is not None:
        stmt = stmt.where(BloodRequest.id.in_(request_ids))
    return list(db.scalars(stmt).all())


def to_donor_spec(donor: Donor) -> DonorSpec:
    """Copy the fields the engine needs from a Donor row into a DonorSpec."""
    return DonorSpec(
        donor_id=donor.id,
        blood_type=donor.blood_type,
        lat=float(donor.latitude),
        lon=float(donor.longitude),
        last_donation=donor.last_donated_on,
    )


def to_patient_spec(request: BloodRequest) -> PatientSpec:
    """Copy a BloodRequest and its patient/hospital details into a spec; raises ValueError if any are missing."""
    patient = request.patient
    if patient is None:
        raise ValueError(f"Blood request {request.id} has no patient")
    hospital = patient.hospital
    if hospital is None:
        raise ValueError(f"Blood request {request.id} has no hospital")
    if hospital.latitude is None or hospital.longitude is None:
        raise ValueError(
            f"Blood request {request.id}: hospital {hospital.id} has no coordinates"
        )
    return PatientSpec(
        request_id=request.id,
        blood_type=patient.blood_type,
        urgency=request.urgency,
        units_needed=request.units,
        hospital_lat=float(hospital.latitude),
        hospital_lon=float(hospital.longitude),
    )


def _find_candidates_near_hospitals(
    db: Session,
    patients: list[PatientSpec],
    *,
    radius_km: float,
    today: date,
) -> list[Donor]:
    """Run one candidate query per distinct hospital location and merge the results."""
    blood_types = required_donor_types(patients)
    locations = dict.fromkeys((p.hospital_lat, p.hospital_lon) for p in patients)
    merged: dict[UUID, Donor] = {}
    for lat, lon in locations:
        for donor in find_candidate_donors(
            db,
            blood_types=blood_types,
            center_lat=lat,
            center_lon=lon,
            radius_km=radius_km,
            today=today,
        ):
            merged.setdefault(donor.id, donor)
    return list(merged.values())


def _committed_donor_ids(db: Session, donor_ids: Collection[UUID]) -> set[UUID]:
    """Donors among donor_ids holding a CONTACTED or DONATED match on an open request."""
    if not donor_ids:
        return set()
    stmt = (
        select(Match.donor_id)
        .join(Match.request)
        .where(
            Match.donor_id.in_(donor_ids),
            Match.status.in_(COMMITTED_STATUSES),
            BloodRequest.status == RequestStatus.OPEN,
        )
        .distinct()
    )
    return set(db.scalars(stmt).all())


def _committed_units(db: Session, request_ids: Collection[UUID]) -> dict[UUID, int]:
    """For each request, how many of its units already have a CONTACTED or DONATED donor."""
    rows = db.execute(
        select(Match.request_id, func.count())
        .where(
            Match.request_id.in_(request_ids),
            Match.status.in_(COMMITTED_STATUSES),
        )
        .group_by(Match.request_id)
    ).all()
    return {request_id: count for request_id, count in rows}


def _remaining_patient_specs(db: Session, requests: list[BloodRequest]) -> list[PatientSpec]:
    """PatientSpecs asking only for the units no donor is committed to yet."""
    committed = _committed_units(db, [r.id for r in requests])
    specs = []
    for request in requests:
        spec = to_patient_spec(request)
        remaining = spec.units_needed - committed.get(request.id, 0)
        if remaining > 0:
            specs.append(dataclasses.replace(spec, units_needed=remaining))
    return specs


def _delete_suggestions(db: Session, request_ids: Collection[UUID]) -> None:
    """Delete the SUGGESTED matches of these requests; other statuses are kept."""
    db.execute(
        delete(Match).where(
            Match.request_id.in_(request_ids),
            Match.status == MatchStatus.SUGGESTED,
        )
    )


def _forbid_declined_pairs(db: Session, cost: CostMatrix) -> CostMatrix:
    """Return a copy of cost with inf wherever the donor has declined that request."""
    donor_columns = {d.donor_id: j for j, d in enumerate(cost.donors)}
    if not donor_columns:
        return cost
    request_ids = {p.request_id for p in cost.row_patients}
    declined = db.execute(
        select(Match.request_id, Match.donor_id).where(
            Match.request_id.in_(request_ids),
            Match.donor_id.in_(donor_columns),
            Match.status == MatchStatus.DECLINED,
        )
    ).all()
    if not declined:
        return cost

    declined_by_request: dict[UUID, list[int]] = {}
    for request_id, donor_id in declined:
        declined_by_request.setdefault(request_id, []).append(donor_columns[donor_id])
    matrix = [list(row) for row in cost.matrix]
    for i, patient in enumerate(cost.row_patients):
        for j in declined_by_request.get(patient.request_id, ()):
            matrix[i][j] = math.inf
    return dataclasses.replace(cost, matrix=matrix)


def run_matching(
    db: Session,
    *,
    hospital_id: UUID | None = None,
    request_ids: Collection[UUID] | None = None,
    weights: CostWeights | None = None,
    today: date | None = None,
) -> MatchingRun:
    """Match open requests to donors, replacing their SUGGESTED matches with the result.
    Adds and flushes new matches; the caller commits."""
    weights = DEFAULT_WEIGHTS if weights is None else weights
    today = date.today() if today is None else today

    empty_run = MatchingRun(
        matches=[],
        unmatched_request_ids=(),
        total_cost=0.0,
        candidate_count=0,
        patient_unit_count=0,
    )
    requests = load_open_requests(db, hospital_id=hospital_id, request_ids=request_ids)
    if not requests:
        return empty_run
    patients = _remaining_patient_specs(db, requests)
    if not patients:
        # Every unit already has a committed donor, so leftover suggestions are stale.
        _delete_suggestions(db, [r.id for r in requests])
        db.flush()
        return empty_run

    # Fetch with the same radius the cost matrix prices with, so they cannot disagree.
    candidates = _find_candidates_near_hospitals(
        db, patients, radius_km=weights.max_radius_km, today=today
    )
    committed = _committed_donor_ids(db, [d.id for d in candidates])
    donors = [to_donor_spec(d) for d in candidates if d.id not in committed]

    cost = build_cost_matrix(patients, donors, weights=weights, today=today)
    cost = _forbid_declined_pairs(db, cost)
    assignments = to_assignments(cost, solve_assignment(cost.matrix))

    # Covers skipped requests too, so a request that is now fully covered loses its
    # leftover suggestions rather than keeping them.
    _delete_suggestions(db, [r.id for r in requests])

    patients_by_id = {p.request_id: p for p in patients}
    donors_by_id = {d.donor_id: d for d in donors}
    matches: list[Match] = []
    unmatched: list[UUID] = []
    for assignment in assignments:
        if assignment.donor_id is None:
            unmatched.append(assignment.request_id)
            continue
        patient = patients_by_id[assignment.request_id]
        donor = donors_by_id[assignment.donor_id]
        matches.append(
            Match(
                request_id=assignment.request_id,
                donor_id=assignment.donor_id,
                status=MatchStatus.SUGGESTED,
                score=assignment.cost,
                distance_km=haversine_km(
                    patient.hospital_lat, patient.hospital_lon, donor.lat, donor.lon
                ),
            )
        )
    db.add_all(matches)
    db.flush()

    return MatchingRun(
        matches=matches,
        unmatched_request_ids=tuple(unmatched),
        total_cost=sum(a.cost for a in assignments),
        candidate_count=len(donors),
        patient_unit_count=len(cost.row_patients),
    )
