import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.enums import MatchStatus
from app.models.blood_request import BloodRequest
from app.models.match import Match
from app.models.patient import Patient
from app.schemas.request import RequestIn

ALLOWED_TRANSITIONS: dict[MatchStatus, set[MatchStatus]] = {
    MatchStatus.SUGGESTED: {MatchStatus.CONTACTED},
    MatchStatus.CONTACTED: {MatchStatus.DONATED, MatchStatus.DECLINED},
}


class PatientNotFound(Exception):
    pass


class PatientBelongsToOtherHospital(Exception):
    pass


class MatchNotFound(Exception):
    pass


class MatchBelongsToOtherHospital(Exception):
    pass


class InvalidStatusChange(Exception):
    def __init__(self, current: MatchStatus, new: MatchStatus):
        self.current = current
        self.new = new
        super().__init__(f"Cannot move from {current.value} to {new.value}")


def create_request(db: Session, hospital_id: uuid.UUID, data: RequestIn) -> BloodRequest:
    patient = db.get(Patient, data.patient_id)
    if patient is None:
        raise PatientNotFound(data.patient_id)
    if patient.hospital_id != hospital_id:
        raise PatientBelongsToOtherHospital(data.patient_id)

    request = BloodRequest(
        patient_id=data.patient_id,
        urgency=data.urgency,
        units=data.units,
        required_by=data.required_by,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


def list_requests(db: Session, hospital_id: uuid.UUID) -> list[BloodRequest]:
    stmt = (
        select(BloodRequest)
        .join(BloodRequest.patient)
        .where(Patient.hospital_id == hospital_id)
        .order_by(BloodRequest.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def get_match_for_hospital(db: Session, match_id: uuid.UUID, hospital_id: uuid.UUID) -> Match:
    match = db.scalar(
        select(Match)
        .options(joinedload(Match.request).joinedload(BloodRequest.patient))
        .where(Match.id == match_id)
    )
    if match is None:
        raise MatchNotFound(match_id)
    if match.request.patient.hospital_id != hospital_id:
        raise MatchBelongsToOtherHospital(match_id)
    return match


def change_match_status(db: Session, match: Match, new_status: MatchStatus) -> Match:
    if new_status not in ALLOWED_TRANSITIONS.get(match.status, set()):
        raise InvalidStatusChange(match.status, new_status)
    match.status = new_status
    db.commit()
    db.refresh(match)
    return match
