"""Request and response models for the super admin's hospital management."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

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
