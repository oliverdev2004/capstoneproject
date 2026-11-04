"""Request and response models for the matching endpoints."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel

from app.core.enums import BloodType, MatchStatus, Urgency


class MatchingRunIn(BaseModel):
    """Optional body of POST /matching/run; request_ids restricts the run."""

    request_ids: list[UUID] | None = None


class DonorSuggestionOut(BaseModel):
    """One donor recorded against a request, with the details needed to call them.

    Built from a Match row joined with its Donor and the donor's User (for phone), so
    it is constructed field by field rather than from a single ORM object.
    """

    match_id: UUID
    donor_id: UUID
    full_name: str
    phone: str
    blood_type: BloodType
    distance_km: float
    score: float
    status: MatchStatus
    last_donated_on: date | None


class UnmatchedUnitOut(BaseModel):
    """A request that the run could not fully fill, and by how many units."""

    request_id: UUID
    units_unfilled: int


class MatchingRunOut(BaseModel):
    """Summary of one matching run."""

    matched_units: int
    unmatched_units: list[UnmatchedUnitOut]
    total_cost: float
    candidate_count: int
    patient_unit_count: int


class RequestSuggestionsOut(BaseModel):
    """A request and its recorded donors, best (lowest score) first."""

    request_id: UUID
    patient_blood_type: BloodType
    urgency: Urgency
    units_needed: int
    units_matched: int
    suggestions: list[DonorSuggestionOut]
