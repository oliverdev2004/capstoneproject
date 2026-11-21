"""Super admin: manage hospitals and look through the donors.

Hospitals are created with their staff login, edited, suspended and reactivated.

A hospital is suspended by deactivating its staff user (users.is_active). That one flag
already blocks login, refresh and every request made with an existing access token,
and matching skips the open requests of a suspended hospital. Nothing is deleted.
"""

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import ColumnElement, and_, func, not_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.enums import BloodType, MatchStatus, RequestStatus, UserRole
from app.core.security import hash_password
from app.database import get_db
from app.matching.distance import haversine_km
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.hospital import Hospital
from app.models.match import Match
from app.models.patient import Patient
from app.models.user import User
from app.schemas.admin import (
    AdminDonorContact,
    AdminDonorOut,
    AdminDonorPage,
    AdminDonorSummary,
    AdminHospitalCreate,
    AdminHospitalOut,
    AdminHospitalUpdate,
    BloodTypeCount,
)
from app.services.eligibility import (
    COOLDOWN_DAYS,
    MAX_AGE_YEARS,
    MIN_AGE_YEARS,
    MIN_WEIGHT_KG,
    EligibilityStatus,
    check_eligibility,
)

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


# --- donors -----------------------------------------------------------------------
#
# The list is two queries per page whatever the page size: one count and one page of
# donors with their account and donation count (a correlated subquery, not a query
# per donor), plus one small query for the hospitals used to describe the area.

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100
# 0.1 degrees is about 11 km north-south: enough to see the area, not the address.
AREA_DECIMALS = 1


def _birth_date_years_before(today: date, years: int) -> date:
    """Latest date of birth at which someone is at least `years` old on today; a
    29 February today maps to 28 February, as in app.services.eligibility.age_on."""
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        return today.replace(year=today.year - years, day=28)


def _eligible_clause(today: date) -> ColumnElement[bool]:
    """SQL for check_eligibility(...).status == ELIGIBLE, so the list can be filtered
    and counted in the database. tests/test_admin_donors.py checks the two agree."""
    return and_(
        Donor.is_available.is_(True),
        Donor.weight_kg >= MIN_WEIGHT_KG,
        # Age between MIN and MAX inclusive: at least MIN, and not yet MAX + 1.
        Donor.date_of_birth <= _birth_date_years_before(today, MIN_AGE_YEARS),
        Donor.date_of_birth > _birth_date_years_before(today, MAX_AGE_YEARS + 1),
        or_(
            Donor.last_donated_on.is_(None),
            Donor.last_donated_on <= today - timedelta(days=COOLDOWN_DAYS),
        ),
    )


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _nearest_hospital(hospitals, lat: float, lon: float) -> tuple[str | None, float | None]:
    if not hospitals:
        return None, None
    name, km = min(
        ((h.name, haversine_km(lat, lon, h.latitude, h.longitude)) for h in hospitals),
        key=lambda pair: pair[1],
    )
    return name, round(km, 1)


@router.get("/donors", response_model=AdminDonorPage)
def list_donors(
    page: int = Query(1, ge=1),
    page_size: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    blood_type: BloodType | None = None,
    available: bool | None = None,
    eligible: bool | None = None,
    search: str | None = Query(None, max_length=200, description="Part of the name, any case"),
    db: Session = Depends(get_db),
):
    """Every donor, sorted by name, a page at a time. Phone numbers are not included."""
    today = date.today()

    conditions = []
    if blood_type is not None:
        conditions.append(Donor.blood_type == blood_type)
    if available is not None:
        conditions.append(Donor.is_available.is_(available))
    if eligible is not None:
        clause = _eligible_clause(today)
        conditions.append(clause if eligible else not_(clause))
    if search and search.strip():
        pattern = f"%{_escape_like(search.strip())}%"
        conditions.append(Donor.full_name.ilike(pattern, escape="\\"))

    total = db.scalar(select(func.count(Donor.id)).where(*conditions))

    donation_count = (
        select(func.count(Match.id))
        .where(Match.donor_id == Donor.id, Match.status == MatchStatus.DONATED)
        .correlate(Donor)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Donor, User.is_active, User.created_at, donation_count)
        .join(User, Donor.user_id == User.id)
        .where(*conditions)
        .order_by(func.lower(Donor.full_name), Donor.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    hospitals = (
        db.execute(select(Hospital.name, Hospital.latitude, Hospital.longitude)).all() if rows else []
    )

    items = []
    for donor, is_active, created_at, donations in rows:
        result = check_eligibility(donor, today=today)
        cooldown_ends = (
            donor.last_donated_on + timedelta(days=COOLDOWN_DAYS)
            if donor.last_donated_on is not None
            else None
        )
        nearest, nearest_km = _nearest_hospital(hospitals, donor.latitude, donor.longitude)
        items.append(
            AdminDonorOut(
                id=donor.id,
                full_name=donor.full_name,
                blood_type=donor.blood_type,
                is_available=donor.is_available,
                eligible=result.status is EligibilityStatus.ELIGIBLE,
                eligibility_status=result.status,
                next_eligible_on=cooldown_ends if cooldown_ends and cooldown_ends > today else None,
                last_donated_on=donor.last_donated_on,
                donation_count=donations,
                approx_latitude=round(donor.latitude, AREA_DECIMALS),
                approx_longitude=round(donor.longitude, AREA_DECIMALS),
                nearest_hospital=nearest,
                nearest_hospital_km=nearest_km,
                account_active=is_active,
                created_at=created_at,
            )
        )
    return AdminDonorPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/donors/summary", response_model=AdminDonorSummary)
def donor_summary(db: Session = Depends(get_db)):
    """Donor counts for the whole system, in one grouped query."""
    rows = db.execute(
        select(
            Donor.blood_type,
            func.count(Donor.id),
            func.count(Donor.id).filter(Donor.is_available.is_(True)),
            func.count(Donor.id).filter(_eligible_clause(date.today())),
        ).group_by(Donor.blood_type)
    ).all()
    by_type = {blood_type: count for blood_type, count, _, _ in rows}
    return AdminDonorSummary(
        total=sum(row[1] for row in rows),
        available=sum(row[2] for row in rows),
        eligible=sum(row[3] for row in rows),
        by_blood_type=[
            BloodTypeCount(blood_type=t, count=by_type.get(t, 0)) for t in BloodType
        ],
    )


@router.get("/donors/{donor_id}/contact", response_model=AdminDonorContact)
def donor_contact(donor_id: uuid.UUID, db: Session = Depends(get_db)):
    """The donor's phone number. Kept apart from the list so contact details are only
    loaded when the admin asks for them."""
    phone = db.scalar(select(User.phone).join(Donor, Donor.user_id == User.id).where(Donor.id == donor_id))
    if phone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donor not found")
    return AdminDonorContact(phone=phone)
