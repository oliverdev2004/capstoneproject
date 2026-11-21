"""Request and response models for the super admin's hospital and donor pages."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import BloodType
from app.services.eligibility import EligibilityStatus

# Same rules as donor signup and the hospital's own updates.
PHONE_PATTERN = r"^\d{8}$"


class AdminHospitalCreate(BaseModel):
    """A new hospital and its hospital_staff login, created together.

    The staff phone is both the login and the hospital's contact number, as in the seed
    data; the hospital can change its contact number later from its own profile.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    address: str = Field(min_length=5, max_length=300)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    staff_phone: str = Field(pattern=PHONE_PATTERN)
    password: str = Field(min_length=8, max_length=128)


class AdminHospitalUpdate(BaseModel):
    """Hospital details the admin may edit. The login phone and password are not here."""

    # Unknown fields such as id, user_id or status are rejected rather than ignored.
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    address: str | None = Field(default=None, min_length=5, max_length=300)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("name", "address", "latitude", "longitude")
    @classmethod
    def required_when_sent(cls, value):
        if value is None:
            raise ValueError("This field cannot be cleared")
        return value


class AdminHospitalOut(BaseModel):
    """A hospital as the admin sees it: details, login, status and simple counts."""

    id: uuid.UUID
    name: str
    # The hospital's contact number, which its staff can change.
    phone: str
    address: str
    latitude: float
    longitude: float
    # The phone the hospital's staff log in with.
    staff_phone: str
    # "suspended" when the staff login is deactivated.
    status: Literal["active", "suspended"]
    created_at: datetime
    patient_count: int
    open_request_count: int


# --- donors -----------------------------------------------------------------------

class AdminDonorOut(BaseModel):
    """One donor in the admin's donor list. The phone number is deliberately left out;
    it is only returned by GET /admin/donors/{id}/contact."""

    id: uuid.UUID
    full_name: str
    blood_type: BloodType
    is_available: bool
    # Same rules as the donor's own eligibility page (app.services.eligibility).
    eligible: bool
    eligibility_status: EligibilityStatus
    # The day the 56-day wait after the last donation ends, while it is still running.
    # Set even when something else (unavailable, age, weight) also blocks the donor.
    next_eligible_on: date | None
    last_donated_on: date | None
    # Donations recorded through the system (matches marked donated). A last donation
    # date given at signup is not counted.
    donation_count: int
    # Location rounded to 0.1 degrees (about 10 km), enough to see the area.
    approx_latitude: float
    approx_longitude: float
    # The closest hospital and how far the donor is from it; null when there are none.
    nearest_hospital: str | None
    nearest_hospital_km: float | None
    account_active: bool
    created_at: datetime


class AdminDonorPage(BaseModel):
    items: list[AdminDonorOut]
    # Donors matching the filters, across all pages.
    total: int
    page: int
    page_size: int


class BloodTypeCount(BaseModel):
    blood_type: BloodType
    count: int


class AdminDonorSummary(BaseModel):
    total: int
    available: int
    eligible: int
    # Every blood type, in the usual O-, O+, A-, ... order, including those with 0.
    by_blood_type: list[BloodTypeCount]


class AdminDonorContact(BaseModel):
    phone: str
