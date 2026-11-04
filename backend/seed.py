import random
from datetime import date, datetime, timedelta, timezone

from faker import Faker
from sqlalchemy import func, select

import app.models  # noqa: F401  (registers every table)
from app.config import get_settings
from app.core.security import hash_password
from app.database import SessionLocal
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.enums import BloodType, RequestStatus, Urgency, UserRole
from app.models.hospital import Hospital
from app.models.patient import Patient
from app.models.user import User

DONOR_COUNT = 300
DEMO_PASSWORD = "demo1234"

# Seed for the hospital/patient step only, so the demo requests are reproducible
# without changing what the donor step generates.
DEMO_SEED = 42

# Login phones use the 01 landline prefix; generated donor phones are all 7xxxxxxx,
# so the two can never collide.
DEMO_HOSPITALS = [
    {
        "name": "AUB Medical Center",
        "phone": "01000001",
        "address": "Cairo Street, Hamra, Beirut",
        "latitude": 33.8988,
        "longitude": 35.4836,
        # (blood type, urgency, units)
        "requests": [
            (BloodType.A_POS, Urgency.CRITICAL, 2),
            (BloodType.O_NEG, Urgency.URGENT, 1),
            (BloodType.B_POS, Urgency.ROUTINE, 1),
            (BloodType.AB_POS, Urgency.ROUTINE, 3),
        ],
    },
    {
        "name": "Saint George Hospital",
        "phone": "01000002",
        "address": "Youssef Sursock Street, Achrafieh, Beirut",
        "latitude": 33.8926,
        "longitude": 35.5174,
        "requests": [
            (BloodType.O_POS, Urgency.CRITICAL, 1),
            (BloodType.A_NEG, Urgency.URGENT, 2),
        ],
    },
]

PATIENT_NOTES = {
    Urgency.CRITICAL: "Active haemorrhage, transfusion needed urgently",
    Urgency.URGENT: "Scheduled surgery, blood needed within the week",
    Urgency.ROUTINE: "Chronic anaemia, routine top-up",
}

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


def seed_hospitals_and_requests(db):
    hospital_count = db.scalar(select(func.count()).select_from(Hospital))
    if hospital_count:
        print(f"Hospitals already seeded ({hospital_count}), skipping")
        return

    taken = set(
        db.scalars(
            select(User.phone).where(User.phone.in_([h["phone"] for h in DEMO_HOSPITALS]))
        ).all()
    )
    if taken:
        print(f"Hospital login phones already in use ({', '.join(sorted(taken))}), skipping")
        return

    rng = random.Random(DEMO_SEED)
    fake = Faker()
    fake.seed_instance(DEMO_SEED)
    password_hash = hash_password(DEMO_PASSWORD)
    today = date.today()
    now = datetime.now(timezone.utc)

    patients = requests = 0
    for spec in DEMO_HOSPITALS:
        user = User(
            phone=spec["phone"], password_hash=password_hash, role=UserRole.HOSPITAL_STAFF
        )
        db.add(user)
        db.flush()  # Hospital has no User relationship, so the id is needed up front
        hospital = Hospital(
            user_id=user.id,
            name=spec["name"],
            phone=spec["phone"],
            address=spec["address"],
            latitude=spec["latitude"],
            longitude=spec["longitude"],
        )
        db.add(hospital)

        for blood_type, urgency, units in spec["requests"]:
            patient = Patient(
                hospital=hospital,
                full_name=fake.name(),
                blood_type=blood_type,
                notes=PATIENT_NOTES[urgency],
            )
            db.add(
                BloodRequest(
                    patient=patient,
                    urgency=urgency,
                    units=units,
                    status=RequestStatus.OPEN,
                    required_by=(
                        today + timedelta(days=rng.randint(2, 5))
                        if urgency == Urgency.CRITICAL
                        else None
                    ),
                    # Staggered so "oldest first" ordering is meaningful; a single
                    # transaction would otherwise give every row the same now().
                    created_at=now - timedelta(hours=rng.randint(1, 72)),
                )
            )
            patients += 1
            requests += 1
        print(f"Hospital '{spec['name']}' created, login phone {spec['phone']}")
    print(f"{patients} patients and {requests} open requests created")


def print_summary(db):
    hospitals = db.scalar(select(func.count()).select_from(Hospital))
    patients = db.scalar(select(func.count()).select_from(Patient))
    open_requests = db.scalar(
        select(func.count())
        .select_from(BloodRequest)
        .where(BloodRequest.status == RequestStatus.OPEN)
    )
    logins = db.execute(
        select(Hospital.name, User.phone)
        .join(User, Hospital.user_id == User.id)
        .order_by(Hospital.name)
    ).all()

    print()
    print(f"Hospitals: {hospitals}, patients: {patients}, open requests: {open_requests}")
    print(f"Hospital logins (password {DEMO_PASSWORD}):")
    for name, phone in logins:
        print(f"  {name}: {phone}")


def main():
    settings = get_settings()
    db = SessionLocal()
    try:
        seed_super_admin(db, settings)
        seed_donors(db)
        seed_hospitals_and_requests(db)
        db.commit()
        print_summary(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()