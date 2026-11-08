import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


class HospitalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    phone: str
    address: str
    latitude: float
    longitude: float


class HospitalUpdate(BaseModel):
    # Unknown fields such as id or user_id are rejected rather than silently ignored.
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, pattern=r"^\d{8}$")
    address: str | None = Field(default=None, min_length=5, max_length=300)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("name", "phone", "address", "latitude", "longitude")
    @classmethod
    def required_when_sent(cls, value):
        if value is None:
            raise ValueError("This field cannot be cleared")
        return value
