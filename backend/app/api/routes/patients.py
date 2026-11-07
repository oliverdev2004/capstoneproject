import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_hospital_scope, require_role
from app.core.enums import UserRole
from app.database import get_db
from app.models.patient import Patient
from app.models.user import User
from app.schemas.patient import PatientIn, PatientOut, PatientUpdate

router = APIRouter(prefix="/patients", tags=["patients"])


def get_caller_hospital(
    _user: User = Depends(require_role(UserRole.HOSPITAL_STAFF)),
    scope: uuid.UUID | None = Depends(get_hospital_scope),
) -> uuid.UUID:
    if scope is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No hospital scope")
    return scope


def _get_patient_for_hospital(db: Session, patient_id: uuid.UUID, hospital_id: uuid.UUID) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    if patient.hospital_id != hospital_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This patient belongs to another hospital",
        )
    return patient


@router.post("", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
def create_patient(
    body: PatientIn,
    hospital_id: uuid.UUID = Depends(get_caller_hospital),
    db: Session = Depends(get_db),
):
    patient = Patient(hospital_id=hospital_id, **body.model_dump())
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return patient


@router.get("", response_model=list[PatientOut])
def list_patients(
    hospital_id: uuid.UUID = Depends(get_caller_hospital),
    db: Session = Depends(get_db),
):
    stmt = select(Patient).where(Patient.hospital_id == hospital_id).order_by(Patient.created_at)
    return db.scalars(stmt).all()


@router.get("/{patient_id}", response_model=PatientOut)
def get_patient(
    patient_id: uuid.UUID,
    hospital_id: uuid.UUID = Depends(get_caller_hospital),
    db: Session = Depends(get_db),
):
    return _get_patient_for_hospital(db, patient_id, hospital_id)


@router.patch("/{patient_id}", response_model=PatientOut)
def update_patient(
    patient_id: uuid.UUID,
    body: PatientUpdate,
    hospital_id: uuid.UUID = Depends(get_caller_hospital),
    db: Session = Depends(get_db),
):
    patient = _get_patient_for_hospital(db, patient_id, hospital_id)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(patient, field, value)
    db.commit()
    db.refresh(patient)
    return patient


@router.delete("/{patient_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_patient(
    patient_id: uuid.UUID,
    hospital_id: uuid.UUID = Depends(get_caller_hospital),
    db: Session = Depends(get_db),
):
    patient = _get_patient_for_hospital(db, patient_id, hospital_id)
    db.delete(patient)
    db.commit()
