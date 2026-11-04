"""Decide whether a donor is currently allowed to donate and, if not, why.

Eligibility is derived from the donor's stored attributes on every call and is never
persisted, so a donor whose cooldown has expired becomes eligible again without any
column having to be updated.

Rules fall into two categories:

- NOT_ELIGIBLE: age outside [MIN_AGE_YEARS, MAX_AGE_YEARS] or weight below
  MIN_WEIGHT_KG. These are not resolved by waiting.
- TEMPORARILY_DEFERRED: inside the post-donation cooldown, or marked unavailable.

Every failing rule contributes a reason. When both categories fail, NOT_ELIGIBLE wins.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum

from app.matching.cost import COOLDOWN_DAYS as _MATCHING_COOLDOWN_DAYS
from app.models.donor import Donor

MIN_AGE_YEARS = 18
MAX_AGE_YEARS = 65
MIN_WEIGHT_KG = 50
# Shared with the matcher's recency penalty so the two cannot drift apart.
COOLDOWN_DAYS = _MATCHING_COOLDOWN_DAYS


class EligibilityStatus(str, Enum):
    ELIGIBLE = "eligible"
    TEMPORARILY_DEFERRED = "temporarily_deferred"
    NOT_ELIGIBLE = "not_eligible"


@dataclass(frozen=True)
class EligibilityResult:
    """Outcome of an eligibility check.

    reasons is empty when status is ELIGIBLE. next_eligible_on is set only when the
    donation cooldown is the sole thing blocking the donor.
    """

    status: EligibilityStatus
    reasons: tuple[str, ...]
    next_eligible_on: date | None


def age_on(date_of_birth: date, today: date) -> int:
    """Return the age in completed years on today."""
    had_birthday = (today.month, today.day) >= (date_of_birth.month, date_of_birth.day)
    return today.year - date_of_birth.year - (0 if had_birthday else 1)


def _format_date(d: date) -> str:
    """Format a date as e.g. "12 March 2027" (no zero padding, portable across OSes)."""
    return f"{d.day} {d.strftime('%B %Y')}"


def check_eligibility(donor: Donor, *, today: date | None = None) -> EligibilityResult:
    """Evaluate every eligibility rule for donor as of today (defaults to date.today())."""
    if today is None:
        today = date.today()

    permanent: list[str] = []
    temporary: list[str] = []
    cooldown_ends: date | None = None

    age = age_on(donor.date_of_birth, today)
    if age < MIN_AGE_YEARS:
        permanent.append(f"You must be at least {MIN_AGE_YEARS} years old")
    elif age > MAX_AGE_YEARS:
        permanent.append(f"You must be {MAX_AGE_YEARS} years old or younger")

    if donor.weight_kg < MIN_WEIGHT_KG:
        permanent.append(f"You must weigh at least {MIN_WEIGHT_KG} kg")

    if donor.last_donated_on is not None:
        next_allowed = donor.last_donated_on + timedelta(days=COOLDOWN_DAYS)
        if today < next_allowed:
            cooldown_ends = next_allowed
            temporary.append(f"You can donate again on {_format_date(next_allowed)}")

    if not donor.is_available:
        temporary.append("Your profile is marked as unavailable")

    if permanent:
        status = EligibilityStatus.NOT_ELIGIBLE
    elif temporary:
        status = EligibilityStatus.TEMPORARILY_DEFERRED
    else:
        status = EligibilityStatus.ELIGIBLE

    cooldown_is_sole_blocker = (
        cooldown_ends is not None and not permanent and len(temporary) == 1
    )
    return EligibilityResult(
        status=status,
        reasons=tuple(permanent + temporary),
        next_eligible_on=cooldown_ends if cooldown_is_sole_blocker else None,
    )


def is_eligible(donor: Donor, *, today: date | None = None) -> bool:
    """Return True if donor may donate as of today."""
    return check_eligibility(donor, today=today).status is EligibilityStatus.ELIGIBLE
