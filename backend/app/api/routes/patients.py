import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_caller_hospital
from app.core.enums import MatchStatus, RequestStatus
from app.database import get_db
from app.models.blood_request import BloodRequest
from app.models.match import Match
from app.models.patient import Patient
from app.schemas.patient import PatientIn, PatientOut, PatientUpdate

router = APIRouter(prefix="/patients", tags=["patients"])


def _get_patient_for_hospital(db: Session, patient_id: uuid.UUID, hospital_id: uuid.UUID) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    # Another hospital's patient is reported as missing, so its existence is not revealed.
    if patient.hospital_id != hospital_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found",
        )
    return patient


def _has_committed_matches(db: Session, patient_id: uuid.UUID) -> bool:
    """True if one of the patient's open requests has a contacted or donated match."""
    count = db.scalar(
        select(func.count())
        .select_from(Match)
        .join(Match.request)
        .where(
            BloodRequest.patient_id == patient_id,
            BloodRequest.status == RequestStatus.OPEN,
            Match.status.in_((MatchStatus.CONTACTED, MatchStatus.DONATED)),
        )
    )
    return bool(count)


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
    changes = body.model_dump(exclude_unset=True)
    # Sending the current blood type again is not a change.
    blood_type_changed = "blood_type" in changes and changes["blood_type"] != patient.blood_type
    if blood_type_changed and _has_committed_matches(db, patient.id):
        # Contacted or donated donors were matched on the old blood type, so changing it
        # could leave them incompatible with the patient.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The blood type cannot be changed while donors are contacted or have donated for this patient",
        )
    for field, value in changes.items():
        setattr(patient, field, value)
    if blood_type_changed:
        # Suggestions were made for the old blood type, so they no longer apply.
        db.execute(
            delete(Match).where(
                Match.request_id.in_(
                    select(BloodRequest.id).where(
                        BloodRequest.patient_id == patient.id,
                        BloodRequest.status == RequestStatus.OPEN,
                    )
                ),
                Match.status == MatchStatus.SUGGESTED,
            )
        )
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
    # A donation always blocks the delete, since deleting would erase that history.
    # A contacted donor only blocks it while the request is open: once the request is
    # fulfilled or cancelled, a leftover contacted match is no longer in progress.
    blocking = db.scalar(
        select(func.count())
        .select_from(Match)
        .join(Match.request)
        .where(
            BloodRequest.patient_id == patient.id,
            or_(
                Match.status == MatchStatus.DONATED,
                and_(
                    Match.status == MatchStatus.CONTACTED,
                    BloodRequest.status == RequestStatus.OPEN,
                ),
            ),
        )
    ) or 0
    if blocking:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This patient has donated matches, or contacted donors on an open "
                "request, and cannot be deleted"
            ),
        )
    db.delete(patient)
    db.commit()
