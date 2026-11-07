from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.enums import UserRole
from app.database import get_db
from app.models.donor import Donor
from app.models.user import User
from app.schemas.donor import DonorOut, DonorSignup, DonorUpdate
from app.services.donor_service import PhoneAlreadyRegistered, create_donor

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
