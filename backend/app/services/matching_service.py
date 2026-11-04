"""Bridge between the database and the database-free engine in app.matching.

This module may import from app.models and app.matching; nothing in app.matching may
import from here.

The first stage of the pipeline is candidate selection: one SQL query narrows the
donor table using every rule the database can check cheaply, then haversine distance
refines the result in Python.

The engine works on frozen dataclasses and must never receive SQLAlchemy objects.
to_donor_spec and to_patient_spec are the only place that translation happens; the
specs they return copy plain values and stay usable after the session is closed.
"""

import math
from collections.abc import Collection, Iterable
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import case, select
from sqlalchemy.orm import Session, contains_eager, joinedload

from app.core.enums import BloodType, RequestStatus, Urgency
from app.matching.compatibility import compatible_donors
from app.matching.distance import haversine_km
from app.matching.types import DonorSpec, PatientSpec
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.patient import Patient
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


def required_donor_types(patients: Iterable[PatientSpec]) -> set[BloodType]:
    """Return every donor blood type that can give to at least one of patients."""
    types: set[BloodType] = set()
    for patient in patients:
        types |= compatible_donors(patient.blood_type)
    return types


def bounding_box(
    center_lat: float, center_lon: float, radius_km: float
) -> tuple[float, float, float, float]:
    """Return (min_lat, max_lat, min_lon, max_lon) of a box containing the circle.

    The box is padded by BOX_SAFETY_MARGIN so it is always a superset of the circle of
    radius_km around the centre. If the circle reaches a pole, or the box would cross
    the ±180° meridian, the longitude range falls back to [-180, 180]: clamping a
    wrapped range instead would exclude donors on the other side of the meridian.
    """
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
    """Latest date of birth at which someone is at least `years` old on today.

    Matches app.services.eligibility.age_on, including a 29 February today mapping to
    28 February in a non-leap birth year.
    """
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
    """Return eligible, available donors of blood_types within radius_km of the centre.

    today defaults to date.today().
    """
    if not blood_types:
        return []
    if today is None:
        today = date.today()

    # Without PostGIS the database cannot compute great-circle distance, so a lat/lon
    # box narrows the table to something small enough for Python to refine exactly.
    # The resulting candidate count sets the size of the cost matrix, and with it the
    # cubic cost of the Hungarian solver.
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
    """Return open requests, most urgent first and oldest first within an urgency.

    hospital_id restricts to requests for that hospital's patients; request_ids
    restricts to those requests. Both may be combined; with neither, every open
    request across all hospitals is returned.

    Each request's patient and the patient's hospital are loaded in the same query,
    so converting the result with to_patient_spec issues no further queries.
    """
    stmt = (
        select(BloodRequest)
        .join(BloodRequest.patient)
        .options(contains_eager(BloodRequest.patient).joinedload(Patient.hospital))
        .where(BloodRequest.status == RequestStatus.OPEN)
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
    """Copy a BloodRequest, its patient's blood type and hospital location into a spec.

    Raises ValueError naming the request if the patient or hospital is missing or the
    hospital has no coordinates, so a None never reaches the engine.
    """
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
