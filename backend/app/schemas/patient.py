import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import BloodType


class PatientIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    blood_type: BloodType
    notes: str | None = Field(default=None, max_length=500)


class PatientUpdate(BaseModel):
    # Unknown fields such as id or hospital_id are rejected rather than silently ignored.
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    blood_type: BloodType | None = None
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("full_name", "blood_type")
    @classmethod
    def required_when_sent(cls, value):
        if value is None:
            raise ValueError("This field cannot be cleared")
        return value


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    blood_type: BloodType
    notes: str | None
