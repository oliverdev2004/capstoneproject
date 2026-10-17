import random
from datetime import date, timedelta

from faker import Faker
from sqlalchemy import func, select

import app.models  # noqa: F401  (registers every table)
from app.config import get_settings
from app.core.security import hash_password
from app.database import SessionLocal
from app.models.donor import Donor
from app.models.enums import BloodType, UserRole
from app.models.user import User

DONOR_COUNT = 300
DEMO_PASSWORD = "demo1234"

# Rough blood-type spread in the general population (weights, not exact percentages)
BLOOD_WEIGHTS = {
    BloodType.O_POS: 37,
    BloodType.A_POS: 27,
    BloodType.B_POS: 9,
    BloodType.AB_POS: 3,
    BloodType.O_NEG: 7,
    BloodType.A_NEG: 6,
    BloodType.B_NEG: 2,
    BloodType.AB_NEG: 1,
}

# Rough bounding box around Beirut
LAT_RANGE = (33.85, 33.92)
LON_RANGE = (35.45, 35.56)


def seed_super_admin(db, settings):
    existing = db.scalar(select(User).where(User.phone == settings.admin_phone))
    if existing:
        print("Super admin already exists, skipping")
        return
    db.add(
        User(
            phone=settings.admin_phone,
            password_hash=hash_password(settings.admin_password),
            role=UserRole.SUPER_ADMIN,
        )
    )
    print("Super admin created")


def seed_donors(db):
    donor_count = db.scalar(select(func.count()).select_from(Donor))
    to_create = DONOR_COUNT - donor_count
    if to_create <= 0:
        print(f"Donors already seeded ({donor_count}), skipping")
        return

    fake = Faker()
    used_phones = set(db.scalars(select(User.phone)).all())
    password_hash = hash_password(DEMO_PASSWORD)  # hash once, reuse for all demo donors
    blood_types = list(BLOOD_WEIGHTS)
    weights = list(BLOOD_WEIGHTS.values())
    today = date.today()

    created = 0
    while created < to_create:
        phone = str(random.randint(70_000_000, 79_999_999))
        if phone in used_phones:
            continue
        used_phones.add(phone)

        age_days = random.randint(18, 60) * 365 + random.randint(0, 364)
        last_donated = None
        if random.random() < 0.6:
            last_donated = today - timedelta(days=random.randint(0, 365))

        db.add(
            Donor(
                user=User(phone=phone, password_hash=password_hash, role=UserRole.DONOR),
                full_name=fake.name(),
                date_of_birth=today - timedelta(days=age_days),
                weight_kg=random.randint(50, 110),
                blood_type=random.choices(blood_types, weights)[0],
                latitude=round(random.uniform(*LAT_RANGE), 6),
                longitude=round(random.uniform(*LON_RANGE), 6),
                is_available=random.random() < 0.9,
                last_donated_on=last_donated,
            )
        )
        created += 1
    print(f"{created} donors created (total {donor_count + created})")

def main():
    settings = get_settings()
    db = SessionLocal()
    try:
        seed_super_admin(db, settings)
        seed_donors(db)
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()