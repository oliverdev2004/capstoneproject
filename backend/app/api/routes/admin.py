"""Super admin: create hospitals with their staff login, edit, suspend and reactivate them.

A hospital is suspended by deactivating its staff user (users.is_active). That one flag
already blocks login, refresh and every request made with an existing access token,
and matching skips the open requests of a suspended hospital. Nothing is deleted.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.enums import RequestStatus, UserRole
from app.core.security import hash_password
from app.database import get_db
from app.models.blood_request import BloodRequest
from app.models.hospital import Hospital
from app.models.patient import Patient
from app.models.user import User
from app.schemas.admin import AdminHospitalCreate, AdminHospitalOut, AdminHospitalUpdate

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_role(UserRole.SUPER_ADMIN))],
)

PHONE_TAKEN = "Phone number already registered"


def _hospital_rows(db: Session, hospital_id: uuid.UUID | None = None):
    """Hospitals with their staff user and counts, in one query."""
    patient_count = (
        select(func.count(Patient.id)).where(Patient.hospital_id == Hospital.id).scalar_subquery()
    )
    open_request_count = (
        select(func.count(BloodRequest.id))
        .join(Patient, BloodRequest.patient_id == Patient.id)
        .where(Patient.hospital_id == Hospital.id, BloodRequest.status == RequestStatus.OPEN)
        .scalar_subquery()
    )
    stmt = (
        select(Hospital, User, patient_count, open_request_count)
        .join(User, Hospital.user_id == User.id)
        .order_by(Hospital.name, Hospital.id)
    )
    if hospital_id is not None:
        stmt = stmt.where(Hospital.id == hospital_id)
    return db.execute(stmt).all()


def _to_out(hospital: Hospital, user: User, patients: int, open_requests: int) -> AdminHospitalOut:
    return AdminHospitalOut(
        id=hospital.id,
        name=hospital.name,
        phone=hospital.phone,
        address=hospital.address,
        latitude=hospital.latitude,
        longitude=hospital.longitude,
        staff_phone=user.phone,
        status="active" if user.is_active else "suspended",
        created_at=hospital.created_at,
        patient_count=patients,
        open_request_count=open_requests,
    )


def _get_out(db: Session, hospital_id: uuid.UUID) -> AdminHospitalOut:
    rows = _hospital_rows(db, hospital_id)
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")
    return _to_out(*rows[0])


def _hospital_and_user(db: Session, hospital_id: uuid.UUID) -> tuple[Hospital, User]:
    row = db.execute(
        select(Hospital, User).join(User, Hospital.user_id == User.id).where(Hospital.id == hospital_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")
    return row[0], row[1]


@router.get("/hospitals", response_model=list[AdminHospitalOut])
def list_hospitals(db: Session = Depends(get_db)):
    return [_to_out(*row) for row in _hospital_rows(db)]


@router.post("/hospitals", response_model=AdminHospitalOut, status_code=status.HTTP_201_CREATED)
def create_hospital(body: AdminHospitalCreate, db: Session = Depends(get_db)):
    if db.scalar(select(User.id).where(User.phone == body.staff_phone)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=PHONE_TAKEN)

    user = User(
        phone=body.staff_phone,
        password_hash=hash_password(body.password),
        role=UserRole.HOSPITAL_STAFF,
    )
    db.add(user)
    try:
        db.flush()
        hospital = Hospital(
            user_id=user.id,
            name=body.name,
            phone=body.staff_phone,
            address=body.address,
            latitude=body.latitude,
            longitude=body.longitude,
        )
        db.add(hospital)
        db.commit()
    except IntegrityError:
        # Another account took the phone between the check and the insert.
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=PHONE_TAKEN)
    return _get_out(db, hospital.id)


@router.get("/hospitals/{hospital_id}", response_model=AdminHospitalOut)
def get_hospital(hospital_id: uuid.UUID, db: Session = Depends(get_db)):
    return _get_out(db, hospital_id)


@router.patch("/hospitals/{hospital_id}", response_model=AdminHospitalOut)
def update_hospital(
    hospital_id: uuid.UUID, body: AdminHospitalUpdate, db: Session = Depends(get_db)
):
    hospital, _user = _hospital_and_user(db, hospital_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(hospital, field, value)
    db.commit()
    return _get_out(db, hospital_id)


@router.post("/hospitals/{hospital_id}/suspend", response_model=AdminHospitalOut)
def suspend_hospital(hospital_id: uuid.UUID, db: Session = Depends(get_db)):
    """Block the hospital's staff from logging in and end their current sessions.

    Patients, requests and matches are kept; matching skips the hospital's open
    requests until it is reactivated.
    """
    _hospital, user = _hospital_and_user(db, hospital_id)
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Hospital is already suspended")
    user.is_active = False
    db.commit()
    return _get_out(db, hospital_id)


@router.post("/hospitals/{hospital_id}/reactivate", response_model=AdminHospitalOut)
def reactivate_hospital(hospital_id: uuid.UUID, db: Session = Depends(get_db)):
    """Let the hospital's staff log in again; its open requests are matched again."""
    _hospital, user = _hospital_and_user(db, hospital_id)
    if user.is_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Hospital is already active")
    user.is_active = True
    db.commit()
    return _get_out(db, hospital_id)
