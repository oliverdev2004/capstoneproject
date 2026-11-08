import uuid
from datetime import date, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.enums import MatchStatus, RequestStatus
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.match import Match
from app.models.patient import Patient
from app.schemas.request import RequestIn
from app.services.eligibility import COOLDOWN_DAYS, EligibilityStatus, check_eligibility

ALLOWED_TRANSITIONS: dict[MatchStatus, set[MatchStatus]] = {
    MatchStatus.SUGGESTED: {MatchStatus.CONTACTED},
    MatchStatus.CONTACTED: {MatchStatus.DONATED, MatchStatus.DECLINED},
}


class PatientNotFound(Exception):
    pass


class PatientBelongsToOtherHospital(Exception):
    pass


class RequestNotFound(Exception):
    pass


class RequestBelongsToOtherHospital(Exception):
    pass


class RequestNotOpen(Exception):
    def __init__(self, current: RequestStatus):
        self.current = current
        super().__init__(f"Only open requests can be cancelled (this one is {current.value})")


class RequestClosed(Exception):
    def __init__(self, current: RequestStatus, new: MatchStatus = MatchStatus.CONTACTED):
        self.current = current
        self.new = new
        action = (
            "donations cannot be recorded"
            if new == MatchStatus.DONATED
            else "donors cannot be contacted"
        )
        super().__init__(f"This request is {current.value}, so {action}")


class MatchNotFound(Exception):
    pass


class MatchBelongsToOtherHospital(Exception):
    pass


class InvalidStatusChange(Exception):
    def __init__(self, current: MatchStatus, new: MatchStatus):
        self.current = current
        self.new = new
        super().__init__(f"Cannot move from {current.value} to {new.value}")


class DonorNotEligible(Exception):
    """The donor may not be contacted, or may not donate, at this point."""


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


def get_request_for_hospital(db: Session, request_id: uuid.UUID, hospital_id: uuid.UUID) -> BloodRequest:
    request = db.scalar(
        select(BloodRequest)
        .options(joinedload(BloodRequest.patient))
        .where(BloodRequest.id == request_id)
    )
    if request is None:
        raise RequestNotFound(request_id)
    if request.patient.hospital_id != hospital_id:
        raise RequestBelongsToOtherHospital(request_id)
    return request


def _lock_request(db: Session, request_id: uuid.UUID) -> BloodRequest | None:
    """Lock the request row until commit, so updates to it run one at a time.

    populate_existing refreshes the copy already loaded in this session, so the status
    read after locking is the latest committed one.
    """
    return db.scalar(
        select(BloodRequest)
        .where(BloodRequest.id == request_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _lock_donor(db: Session, donor_id: uuid.UUID) -> Donor | None:
    """Lock the donor row until commit, so two donations for one donor cannot overlap."""
    return db.scalar(
        select(Donor)
        .where(Donor.id == donor_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _check_can_be_contacted(donor: Donor) -> None:
    result = check_eligibility(donor)
    if result.status is not EligibilityStatus.ELIGIBLE:
        raise DonorNotEligible("This donor cannot be contacted: " + "; ".join(result.reasons))


def _check_can_donate(donor: Donor) -> None:
    # Availability is not checked here: a donor who was available when contacted can still
    # donate. Age, weight and the donation cooldown are checked.
    result = check_eligibility(donor)
    if result.status is EligibilityStatus.NOT_ELIGIBLE:
        raise DonorNotEligible("This donor cannot donate: " + "; ".join(result.reasons))
    if donor.last_donated_on is not None:
        next_allowed = donor.last_donated_on + timedelta(days=COOLDOWN_DAYS)
        if date.today() < next_allowed:
            raise DonorNotEligible(
                f"This donor donated recently and cannot donate again until {next_allowed.isoformat()}"
            )


def cancel_request(db: Session, request_id: uuid.UUID, hospital_id: uuid.UUID) -> BloodRequest:
    request = get_request_for_hospital(db, request_id, hospital_id)
    # Lock the row so a donation cannot be recorded while the request is being cancelled.
    _lock_request(db, request.id)
    if request.status != RequestStatus.OPEN:
        raise RequestNotOpen(request.status)
    request.status = RequestStatus.CANCELLED
    # Unconfirmed suggestions for a cancelled request are removed. Contacted and donated
    # matches are kept as history.
    db.execute(
        delete(Match).where(
            Match.request_id == request.id,
            Match.status == MatchStatus.SUGGESTED,
        )
    )
    db.commit()
    db.refresh(request)
    return request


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
    # Lock the request and the donor first. The checks below then see the latest committed
    # state, and two updates for the same request or donor cannot both pass them.
    request = _lock_request(db, match.request_id)
    donor = _lock_donor(db, match.donor_id)
    if request is None or donor is None:
        raise MatchNotFound(match.id)
    # Re-read the match under the lock, in case it was removed in the meantime.
    refreshed = db.scalar(
        select(Match).where(Match.id == match.id).execution_options(populate_existing=True)
    )
    if refreshed is None:
        raise MatchNotFound(match.id)

    if new_status not in ALLOWED_TRANSITIONS.get(match.status, set()):
        raise InvalidStatusChange(match.status, new_status)
    # Contacting and donating both need an open request: once it is fulfilled or
    # cancelled, recording another donation would exceed or ignore what was asked for.
    if new_status in (MatchStatus.CONTACTED, MatchStatus.DONATED):
        if request.status != RequestStatus.OPEN:
            raise RequestClosed(request.status, new_status)
    if new_status == MatchStatus.CONTACTED:
        _check_can_be_contacted(donor)
    if new_status == MatchStatus.DONATED:
        _check_can_donate(donor)

    match.status = new_status
    if new_status == MatchStatus.DONATED:
        # A donation starts the donor's cooldown.
        donor.last_donated_on = date.today()
        # The donor has just donated, so suggestions they hold for other requests are void.
        db.execute(
            delete(Match).where(
                Match.donor_id == donor.id,
                Match.status == MatchStatus.SUGGESTED,
                Match.id != match.id,
            )
        )
        db.flush()
        donated_count = db.scalar(
            select(func.count())
            .select_from(Match)
            .where(
                Match.request_id == request.id,
                Match.status == MatchStatus.DONATED,
            )
        ) or 0
        # Once every unit is donated, the request is fulfilled and no longer matched.
        if donated_count >= request.units and request.status == RequestStatus.OPEN:
            request.status = RequestStatus.FULFILLED
            # Donors who were only suggested are no longer needed.
            db.execute(
                delete(Match).where(
                    Match.request_id == request.id,
                    Match.status == MatchStatus.SUGGESTED,
                )
            )

    db.commit()
    db.refresh(match)
    return match
