from dataclasses import dataclass
from datetime import date
from uuid import UUID

from app.models.enums import BloodType, Urgency


@dataclass(frozen=True)
class PatientSpec:
    request_id: UUID
    blood_type: BloodType
    urgency: Urgency
    units_needed: int
    hospital_lat: float
    hospital_lon: float


@dataclass(frozen=True)
class DonorSpec:
    donor_id: UUID
    blood_type: BloodType
    lat: float
    lon: float
    last_donation: date | None


@dataclass(frozen=True)
class Assignment:
    request_id: UUID
    donor_id: UUID | None
    cost: float