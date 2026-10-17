from app.core.enums import BloodType

# Red-cell compatibility: a patient may receive from a donor whose ABO antigens are a
# subset of their own; an Rh-negative patient may only receive Rh-negative blood.
COMPATIBLE_DONORS: dict[BloodType, frozenset[BloodType]] = {
    BloodType.O_NEG: frozenset({BloodType.O_NEG}),
    BloodType.O_POS: frozenset({BloodType.O_NEG, BloodType.O_POS}),
    BloodType.A_NEG: frozenset({BloodType.O_NEG, BloodType.A_NEG}),
    BloodType.A_POS: frozenset(
        {BloodType.O_NEG, BloodType.O_POS, BloodType.A_NEG, BloodType.A_POS}
    ),
    BloodType.B_NEG: frozenset({BloodType.O_NEG, BloodType.B_NEG}),
    BloodType.B_POS: frozenset(
        {BloodType.O_NEG, BloodType.O_POS, BloodType.B_NEG, BloodType.B_POS}
    ),
    BloodType.AB_NEG: frozenset(
        {BloodType.O_NEG, BloodType.A_NEG, BloodType.B_NEG, BloodType.AB_NEG}
    ),
    BloodType.AB_POS: frozenset(BloodType),
}


def can_donate(donor_type: BloodType, patient_type: BloodType) -> bool:
    """True if a donor of donor_type can give red cells to a patient of patient_type."""
    return donor_type in COMPATIBLE_DONORS[patient_type]


def compatible_donors(patient_type: BloodType) -> frozenset[BloodType]:
    """All donor blood types a patient of patient_type can receive red cells from."""
    return COMPATIBLE_DONORS[patient_type]
