from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.enums import UserRole
from app.database import get_db
from app.models.hospital import Hospital
from app.models.user import User
from app.schemas.hospital import HospitalOut, HospitalUpdate

router = APIRouter(prefix="/hospitals", tags=["hospitals"])


def _my_hospital(user: User, db: Session) -> Hospital:
    hospital = db.scalar(select(Hospital).where(Hospital.user_id == user.id))
    if hospital is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital profile not found")
    return hospital


@router.get("/me", response_model=HospitalOut)
def get_my_hospital(
    user: User = Depends(require_role(UserRole.HOSPITAL_STAFF)),
    db: Session = Depends(get_db),
):
    return _my_hospital(user, db)


@router.patch("/me", response_model=HospitalOut)
def update_my_hospital(
    body: HospitalUpdate,
    user: User = Depends(require_role(UserRole.HOSPITAL_STAFF)),
    db: Session = Depends(get_db),
):
    hospital = _my_hospital(user, db)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(hospital, field, value)
    db.commit()
    db.refresh(hospital)
    return hospital
