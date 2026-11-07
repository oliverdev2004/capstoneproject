import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import MatchStatus, RequestStatus, Urgency


class RequestIn(BaseModel):
    patient_id: uuid.UUID
    urgency: Urgency
    units: int = Field(default=1, ge=1, le=10)
    required_by: date | None = None

    @field_validator("required_by")
    @classmethod
    def not_in_the_past(cls, value: date | None) -> date | None:
        if value is not None and value < date.today():
            raise ValueError("Required-by date cannot be in the past")
        return value


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    urgency: Urgency
    units: int
    status: RequestStatus
    required_by: date | None
    created_at: datetime


class MatchStatusIn(BaseModel):
    status: MatchStatus


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_id: uuid.UUID
    donor_id: uuid.UUID
    status: MatchStatus
    score: float
    distance_km: float
