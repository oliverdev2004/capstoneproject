import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import BloodType, MatchStatus, Urgency
from app.services.eligibility import (
    MAX_AGE_YEARS,
    MIN_AGE_YEARS,
    MIN_WEIGHT_KG,
    EligibilityStatus,
    age_on,
)


class DonorSignup(BaseModel):
    phone: str = Field(pattern=r"^\d{8}$")
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    date_of_birth: date
    weight_kg: int = Field(ge=MIN_WEIGHT_KG, le=300)
    blood_type: BloodType
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    last_donated_on: date | None = None

    @field_validator("date_of_birth")
    @classmethod
    def check_age(cls, value: date) -> date:
        age = age_on(value, date.today())
        if not MIN_AGE_YEARS <= age <= MAX_AGE_YEARS:
            raise ValueError(
                f"Donor must be between {MIN_AGE_YEARS} and {MAX_AGE_YEARS} years old"
            )
        return value

    @field_validator("last_donated_on")
    @classmethod
    def check_last_donation(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Last donation date cannot be in the future")
        return value


class DonorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    date_of_birth: date
    weight_kg: int
    blood_type: BloodType
    latitude: float
    longitude: float
    is_available: bool
    last_donated_on: date | None


class DonorUpdate(BaseModel):
    # last_donated_on cannot be set here. It is recorded when a hospital marks a donation,
    # so a donor cannot clear or backdate their own cooldown. Unknown fields are rejected.
    model_config = ConfigDict(extra="forbid")

    weight_kg: int | None = Field(default=None, ge=MIN_WEIGHT_KG, le=300)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    is_available: bool | None = None

    @field_validator("weight_kg", "latitude", "longitude", "is_available")
    @classmethod
    def required_when_sent(cls, value):
        if value is None:
            raise ValueError("This field cannot be cleared")
        return value


class EligibilityOut(BaseModel):
    """Whether the donor can donate today and, if not, why."""

    status: EligibilityStatus
    reasons: list[str]
    # Set only when the 56-day cooldown is the one thing blocking the donor.
    next_eligible_on: date | None


class DonorHistoryItemOut(BaseModel):
    """One time the donor was suggested for a hospital's request."""

    match_id: uuid.UUID
    hospital_name: str
    urgency: Urgency
    status: MatchStatus
    distance_km: float
    suggested_at: datetime
