import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import BloodType


class PatientIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    blood_type: BloodType
    notes: str | None = Field(default=None, max_length=500)


class PatientUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    blood_type: BloodType | None = None
    notes: str | None = Field(default=None, max_length=500)


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    blood_type: BloodType
    notes: str | None
