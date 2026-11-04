"""Tests for app.services.eligibility.

Donors are constructed in memory and never added to a session, so these tests do not
need a database connection.
"""

import uuid
from datetime import date, timedelta

from app.core.enums import BloodType
from app.models.donor import Donor
from app.services.eligibility import (
    COOLDOWN_DAYS,
    MAX_AGE_YEARS,
    MIN_AGE_YEARS,
    MIN_WEIGHT_KG,
    EligibilityResult,
    EligibilityStatus,
    check_eligibility,
    is_eligible,
)

TODAY = date(2026, 11, 4)


def years_ago(years: int, *, days: int = 0) -> date:
    """Return the date exactly `years` before TODAY, shifted `days` later."""
    return TODAY.replace(year=TODAY.year - years) + timedelta(days=days)


def donor(
    *,
    date_of_birth: date = date(1995, 6, 15),
    weight_kg: int = 70,
    is_available: bool = True,
    last_donated_on: date | None = None,
) -> Donor:
    """Build an unsaved Donor that passes every rule unless overridden."""
    return Donor(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        full_name="Test Donor",
        date_of_birth=date_of_birth,
        weight_kg=weight_kg,
        blood_type=BloodType.O_POS,
        latitude=33.8938,
        longitude=35.5018,
        is_available=is_available,
        last_donated_on=last_donated_on,
    )


def check(d: Donor) -> EligibilityResult:
    return check_eligibility(d, today=TODAY)


def test_fully_eligible_donor() -> None:
    result = check(donor())
    assert result == EligibilityResult(EligibilityStatus.ELIGIBLE, (), None)
    assert is_eligible(donor(), today=TODAY)


def test_too_young() -> None:
    # Turns 18 tomorrow.
    result = check(donor(date_of_birth=years_ago(MIN_AGE_YEARS, days=1)))
    assert result.status is EligibilityStatus.NOT_ELIGIBLE
    assert result.reasons == ("You must be at least 18 years old",)
    assert result.next_eligible_on is None


def test_too_old() -> None:
    # Turned 66 today.
    result = check(donor(date_of_birth=years_ago(MAX_AGE_YEARS + 1)))
    assert result.status is EligibilityStatus.NOT_ELIGIBLE
    assert result.reasons == ("You must be 65 years old or younger",)
    assert result.next_eligible_on is None


def test_exactly_18_allowed() -> None:
    assert is_eligible(donor(date_of_birth=years_ago(MIN_AGE_YEARS)), today=TODAY)


def test_exactly_65_allowed() -> None:
    # Last day before the 66th birthday is still age 65.
    dob = years_ago(MAX_AGE_YEARS + 1, days=1)
    assert is_eligible(donor(date_of_birth=dob), today=TODAY)


def test_underweight() -> None:
    result = check(donor(weight_kg=MIN_WEIGHT_KG - 1))
    assert result.status is EligibilityStatus.NOT_ELIGIBLE
    assert result.reasons == ("You must weigh at least 50 kg",)
    assert result.next_eligible_on is None


def test_exactly_50_kg_allowed() -> None:
    assert is_eligible(donor(weight_kg=MIN_WEIGHT_KG), today=TODAY)


def test_inside_cooldown() -> None:
    last = TODAY - timedelta(days=COOLDOWN_DAYS - 1)
    result = check(donor(last_donated_on=last))
    assert result.status is EligibilityStatus.TEMPORARILY_DEFERRED
    assert result.reasons == ("You can donate again on 5 November 2026",)
    assert result.next_eligible_on == date(2026, 11, 5)


def test_exactly_at_cooldown_boundary_allowed() -> None:
    last = TODAY - timedelta(days=COOLDOWN_DAYS)
    assert is_eligible(donor(last_donated_on=last), today=TODAY)


def test_never_donated() -> None:
    result = check(donor(last_donated_on=None))
    assert result.status is EligibilityStatus.ELIGIBLE


def test_unavailable() -> None:
    result = check(donor(is_available=False))
    assert result.status is EligibilityStatus.TEMPORARILY_DEFERRED
    assert result.reasons == ("Your profile is marked as unavailable",)
    assert result.next_eligible_on is None


def test_multiple_failures_not_eligible_takes_precedence_and_all_reasons_listed() -> None:
    result = check(
        donor(
            date_of_birth=years_ago(MIN_AGE_YEARS, days=1),
            weight_kg=MIN_WEIGHT_KG - 5,
            is_available=False,
            last_donated_on=TODAY - timedelta(days=10),
        )
    )
    assert result.status is EligibilityStatus.NOT_ELIGIBLE
    assert set(result.reasons) == {
        "You must be at least 18 years old",
        "You must weigh at least 50 kg",
        "You can donate again on 20 December 2026",
        "Your profile is marked as unavailable",
    }
    assert result.next_eligible_on is None


def test_next_eligible_on_only_when_cooldown_is_sole_blocker() -> None:
    last = TODAY - timedelta(days=10)
    expected = last + timedelta(days=COOLDOWN_DAYS)

    assert check(donor(last_donated_on=last)).next_eligible_on == expected

    # Cooldown plus another temporary blocker.
    both_temporary = check(donor(last_donated_on=last, is_available=False))
    assert both_temporary.status is EligibilityStatus.TEMPORARILY_DEFERRED
    assert both_temporary.next_eligible_on is None

    # Cooldown plus a permanent blocker.
    with_permanent = check(donor(last_donated_on=last, weight_kg=MIN_WEIGHT_KG - 1))
    assert with_permanent.status is EligibilityStatus.NOT_ELIGIBLE
    assert with_permanent.next_eligible_on is None

    # No cooldown at all.
    assert check(donor(is_available=False)).next_eligible_on is None
    assert check(donor()).next_eligible_on is None


def test_cooldown_expiry_is_derived_not_stored() -> None:
    d = donor(last_donated_on=TODAY - timedelta(days=10))
    assert not is_eligible(d, today=TODAY)
    assert is_eligible(d, today=TODAY + timedelta(days=COOLDOWN_DAYS - 10))
