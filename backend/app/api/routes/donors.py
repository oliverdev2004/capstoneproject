from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.enums import UserRole
from app.database import get_db
from app.models.donor import Donor
from app.models.user import User
from app.models.blood_request import BloodRequest
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.patient import Patient
from app.schemas.donor import (
    DonorHistoryItemOut,
    DonorOut,
    DonorSignup,
    DonorUpdate,
    EligibilityOut,
)
from app.services.donor_service import PhoneAlreadyRegistered, create_donor
from app.services.eligibility import check_eligibility

router = APIRouter(prefix="/donors", tags=["donors"])


def _my_donor(user: User, db: Session) -> Donor:
    donor = db.scalar(select(Donor).where(Donor.user_id == user.id))
    if donor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donor profile not found")
    return donor


@router.post("", response_model=DonorOut, status_code=status.HTTP_201_CREATED)
def signup(body: DonorSignup, db: Session = Depends(get_db)):
    try:
        return create_donor(db, body)
    except PhoneAlreadyRegistered:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Phone number already registered",
        )


@router.get("/me", response_model=DonorOut)
def get_my_profile(
    user: User = Depends(require_role(UserRole.DONOR)),
    db: Session = Depends(get_db),
):
    return _my_donor(user, db)


@router.patch("/me", response_model=DonorOut)
def update_my_profile(
    body: DonorUpdate,
    user: User = Depends(require_role(UserRole.DONOR)),
    db: Session = Depends(get_db),
):
    donor = _my_donor(user, db)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(donor, field, value)
    db.commit()
    db.refresh(donor)
    return donor


@router.get("/me/eligibility", response_model=EligibilityOut)
def get_my_eligibility(
    user: User = Depends(require_role(UserRole.DONOR)),
    db: Session = Depends(get_db),
):
    result = check_eligibility(_my_donor(user, db))
    return EligibilityOut(
        status=result.status,
        reasons=list(result.reasons),
        next_eligible_on=result.next_eligible_on,
    )


@router.get("/me/history", response_model=list[DonorHistoryItemOut])
def get_my_history(
    user: User = Depends(require_role(UserRole.DONOR)),
    db: Session = Depends(get_db),
):
    """Every request the donor was suggested for, newest first.

    Only the hospital name is exposed, never the patient, so a donor learns nothing
    about who the blood is for.
    """
    donor = _my_donor(user, db)
    rows = db.execute(
        select(Match, BloodRequest.urgency, Hospital.name)
        .join(BloodRequest, Match.request_id == BloodRequest.id)
        .join(Patient, BloodRequest.patient_id == Patient.id)
        .join(Hospital, Patient.hospital_id == Hospital.id)
        .where(Match.donor_id == donor.id)
        .order_by(Match.created_at.desc())
    ).all()
    return [
        DonorHistoryItemOut(
            match_id=match.id,
            hospital_name=hospital_name,
            urgency=urgency,
            status=match.status,
            distance_km=match.distance_km,
            suggested_at=match.created_at,
        )
        for match, urgency, hospital_name in rows
    ]
