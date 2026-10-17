"""Build the cost matrix that app.matching.hungarian solves.

Rows are patient-units: a patient needing k units contributes k identical rows, so
each row is matched to at most one donor.

Columns are the real donors in the order given, followed by one dummy column per
row. Row i may only use dummy column dummy_start + i, priced at that row's urgency
penalty. Matching a row to its dummy means "leave this unit unmatched", so a feasible
solution always exists, and leaving a critical unit unmatched costs more than a
routine one.

An allowed real pair costs

    w_distance * distance_factor + w_type * type_penalty + w_recency * recency_penalty

with every factor in [0, 1] and lower meaning better. Forbidden pairs are inf.
"""

import math
from dataclasses import dataclass
from datetime import date

from app.core.enums import BloodType, Urgency
from app.matching.compatibility import can_donate
from app.matching.distance import haversine_km
from app.matching.types import Assignment, DonorSpec, PatientSpec

INF = math.inf

W_DISTANCE = 0.5
W_TYPE = 0.4
W_RECENCY = 0.1
MAX_RADIUS_KM = 50.0
COOLDOWN_DAYS = 56
# Days past the cooldown over which the recency penalty decays from 1 to 0.
RECENCY_DECAY_DAYS = 300

UNMATCHED_CRITICAL = 100.0
UNMATCHED_URGENT = 50.0
UNMATCHED_ROUTINE = 10.0

TYPE_PENALTY_IDENTICAL = 0.0
TYPE_PENALTY_COMPATIBLE = 0.4
# Highest, so O-negative donors (who can give to anyone) are kept for patients who
# need them rather than spent on patients who could take another type.
TYPE_PENALTY_O_NEG_TO_OTHER = 1.0


@dataclass(frozen=True)
class CostWeights:
    """Tunable parameters of the cost function; override fields for sensitivity runs."""

    w_distance: float = W_DISTANCE
    w_type: float = W_TYPE
    w_recency: float = W_RECENCY
    max_radius_km: float = MAX_RADIUS_KM
    cooldown_days: int = COOLDOWN_DAYS
    unmatched_critical: float = UNMATCHED_CRITICAL
    unmatched_urgent: float = UNMATCHED_URGENT
    unmatched_routine: float = UNMATCHED_ROUTINE

    def __post_init__(self) -> None:
        if self.max_radius_km <= 0:
            raise ValueError(f"max_radius_km must be positive, got {self.max_radius_km}")
        if self.cooldown_days < 0:
            raise ValueError(f"cooldown_days must not be negative, got {self.cooldown_days}")

    def unmatched_penalty(self, urgency: Urgency) -> float:
        """Cost of leaving one unit of a patient with this urgency unmatched."""
        return {
            Urgency.CRITICAL: self.unmatched_critical,
            Urgency.URGENT: self.unmatched_urgent,
            Urgency.ROUTINE: self.unmatched_routine,
        }[urgency]


DEFAULT_WEIGHTS = CostWeights()


@dataclass(frozen=True)
class CostMatrix:
    """A cost matrix plus what is needed to map solver output back to patients/donors.

    matrix has len(row_patients) rows and dummy_start + len(row_patients) columns.
    """

    matrix: list[list[float]]
    row_patients: tuple[PatientSpec, ...]
    donors: tuple[DonorSpec, ...]
    dummy_start: int


def type_penalty(donor_type: BloodType, patient_type: BloodType) -> float:
    """Penalty for using donor_type on patient_type; assumes they are compatible."""
    if donor_type == patient_type:
        return TYPE_PENALTY_IDENTICAL
    if donor_type == BloodType.O_NEG:
        return TYPE_PENALTY_O_NEG_TO_OTHER
    return TYPE_PENALTY_COMPATIBLE


def recency_penalty(days_since_donation: int | None, cooldown_days: int) -> float:
    """1.0 for a donor who has just become eligible, falling to 0.0 over 300 days.

    None means the donor has never donated and gets no penalty.
    """
    if days_since_donation is None:
        return 0.0
    penalty = 1.0 - (days_since_donation - cooldown_days) / RECENCY_DECAY_DAYS
    return min(1.0, max(0.0, penalty))


def pair_cost(
    patient: PatientSpec, donor: DonorSpec, weights: CostWeights, today: date
) -> float:
    """Cost of giving one unit from donor to patient, or inf if the pair is forbidden."""
    if not can_donate(donor.blood_type, patient.blood_type):
        return INF

    days_since = None if donor.last_donation is None else (today - donor.last_donation).days
    if days_since is not None and days_since < weights.cooldown_days:
        return INF

    distance = haversine_km(patient.hospital_lat, patient.hospital_lon, donor.lat, donor.lon)
    if distance > weights.max_radius_km:
        return INF

    distance_factor = min(1.0, distance / weights.max_radius_km)
    return (
        weights.w_distance * distance_factor
        + weights.w_type * type_penalty(donor.blood_type, patient.blood_type)
        + weights.w_recency * recency_penalty(days_since, weights.cooldown_days)
    )


def build_cost_matrix(
    patients: list[PatientSpec],
    donors: list[DonorSpec],
    *,
    weights: CostWeights = DEFAULT_WEIGHTS,
    today: date | None = None,
) -> CostMatrix:
    """Expand patients into one row per unit and price every row against every donor.

    Each row also gets its own dummy column, priced at its urgency penalty, so the
    solver can always leave a unit unmatched. today defaults to date.today().
    """
    today = date.today() if today is None else today

    rows: list[PatientSpec] = []
    for patient in patients:
        if patient.units_needed < 1:
            raise ValueError(
                f"Request {patient.request_id} needs {patient.units_needed} units; must be at least 1"
            )
        rows.extend([patient] * patient.units_needed)

    dummy_start = len(donors)
    matrix: list[list[float]] = []
    for i, patient in enumerate(rows):
        real = [pair_cost(patient, donor, weights, today) for donor in donors]
        dummies = [INF] * len(rows)
        dummies[i] = weights.unmatched_penalty(patient.urgency)
        matrix.append(real + dummies)

    return CostMatrix(
        matrix=matrix, row_patients=tuple(rows), donors=tuple(donors), dummy_start=dummy_start
    )


def to_assignments(matrix: CostMatrix, pairs: list[tuple[int, int]]) -> list[Assignment]:
    """Turn solver (row, column) pairs into Assignments, one per patient-unit.

    A row matched to a dummy column becomes an Assignment with donor_id None.
    """
    assignments = []
    for row, col in pairs:
        patient = matrix.row_patients[row]
        donor_id = None if col >= matrix.dummy_start else matrix.donors[col].donor_id
        assignments.append(
            Assignment(request_id=patient.request_id, donor_id=donor_id, cost=matrix.matrix[row][col])
        )
    return assignments
