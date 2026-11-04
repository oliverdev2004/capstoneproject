"""HTTP endpoints for running the matcher and reading its suggestions."""

import uuid
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_hospital_scope
from app.core.enums import MatchStatus
from app.database import get_db
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.match import Match
from app.models.patient import Patient
from app.models.user import User
from app.schemas.match import (
    DonorSuggestionOut,
    MatchingRunIn,
    MatchingRunOut,
    RequestSuggestionsOut,
    UnmatchedUnitOut,
)
from app.services.matching_service import run_matching

router = APIRouter(tags=["matching"])


def _request_not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")


def _visible_request_ids(
    db: Session, request_ids: list[uuid.UUID], hospital_id: uuid.UUID | None
) -> set[uuid.UUID]:
    """The subset of request_ids that exist and belong to hospital_id (if given)."""
    stmt = (
        select(BloodRequest.id)
        .join(BloodRequest.patient)
        .where(BloodRequest.id.in_(request_ids))
    )
    if hospital_id is not None:
        stmt = stmt.where(Patient.hospital_id == hospital_id)
    return set(db.scalars(stmt).all())


@router.post("/matching/run", response_model=MatchingRunOut)
def run_matching_route(
    body: MatchingRunIn | None = None,
    hospital_id: uuid.UUID | None = Depends(get_hospital_scope),
    db: Session = Depends(get_db),
) -> MatchingRunOut:
    """Match open requests to donors and replace their previous suggestions.

    Hospital staff are limited to their own hospital; a super admin runs system-wide.
    Any request id that does not exist, or belongs to another hospital, is a 404.
    """
    request_ids = body.request_ids if body is not None else None
    if request_ids:
        if _visible_request_ids(db, request_ids, hospital_id) != set(request_ids):
            raise _request_not_found()

    run = run_matching(db, hospital_id=hospital_id, request_ids=request_ids)
    # run_matching only flushes; committing is the route's job.
    db.commit()

    unfilled = Counter(run.unmatched_request_ids)
    return MatchingRunOut(
        matched_units=len(run.matches),
        unmatched_units=[
            UnmatchedUnitOut(request_id=request_id, units_unfilled=count)
            for request_id, count in unfilled.items()
        ],
        total_cost=run.total_cost,
        candidate_count=run.candidate_count,
        patient_unit_count=run.patient_unit_count,
    )


@router.get("/requests/{request_id}/suggestions", response_model=RequestSuggestionsOut)
def get_suggestions(
    request_id: uuid.UUID,
    hospital_id: uuid.UUID | None = Depends(get_hospital_scope),
    db: Session = Depends(get_db),
) -> RequestSuggestionsOut:
    """Return the donors recorded for a request, lowest score first.

    Reads existing Match rows; it does not run the matcher. DECLINED matches are left
    out because those donors have already said no.
    """
    request = db.scalar(
        select(BloodRequest)
        .options(joinedload(BloodRequest.patient))
        .where(BloodRequest.id == request_id)
    )
    # Another hospital's request is reported as missing so its id is not revealed.
    if request is None or (
        hospital_id is not None and request.patient.hospital_id != hospital_id
    ):
        raise _request_not_found()

    # Donor names and phone numbers are personal data, shown only to the hospital that
    # owns the request (or a super admin). Logging each view of donor contact data is
    # a later task.
    rows = db.execute(
        select(Match, Donor, User.phone)
        .join(Donor, Match.donor_id == Donor.id)
        .join(User, Donor.user_id == User.id)
        .where(Match.request_id == request_id, Match.status != MatchStatus.DECLINED)
        .order_by(Match.score, Match.id)
    ).all()
    suggestions = [
        DonorSuggestionOut(
            match_id=match.id,
            donor_id=donor.id,
            full_name=donor.full_name,
            phone=phone,
            blood_type=donor.blood_type,
            distance_km=match.distance_km,
            score=match.score,
            status=match.status,
            last_donated_on=donor.last_donated_on,
        )
        for match, donor, phone in rows
    ]
    return RequestSuggestionsOut(
        request_id=request.id,
        patient_blood_type=request.patient.blood_type,
        urgency=request.urgency,
        units_needed=request.units,
        units_matched=len(suggestions),
        suggestions=suggestions,
    )
