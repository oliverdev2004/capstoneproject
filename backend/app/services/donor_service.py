from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import UserRole
from app.core.security import hash_password
from app.models.donor import Donor
from app.models.user import User
from app.schemas.donor import DonorSignup


class PhoneAlreadyRegistered(Exception):
    """Raised when the phone number already has an account."""


def create_donor(db: Session, data: DonorSignup) -> Donor:
    existing = db.scalar(select(User.id).where(User.phone == data.phone))
    if existing is not None:
        raise PhoneAlreadyRegistered(data.phone)

    user = User(
        phone=data.phone,
        password_hash=hash_password(data.password),
        role=UserRole.DONOR,
    )
    donor = Donor(
        user=user,
        full_name=data.full_name,
        date_of_birth=data.date_of_birth,
        weight_kg=data.weight_kg,
        blood_type=data.blood_type,
        latitude=data.latitude,
        longitude=data.longitude,
        last_donated_on=data.last_donated_on,
    )
    db.add(donor)
    try:
        db.commit()
    except IntegrityError:
        # A concurrent signup with the same phone got there first.
        db.rollback()
        raise PhoneAlreadyRegistered(data.phone)
    db.refresh(donor)
    return donor
