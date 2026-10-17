import math
import subprocess
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.core.enums import BloodType, Urgency
from app.matching.cost import (
    COOLDOWN_DAYS,
    MAX_RADIUS_KM,
    TYPE_PENALTY_COMPATIBLE,
    TYPE_PENALTY_IDENTICAL,
    TYPE_PENALTY_O_NEG_TO_OTHER,
    UNMATCHED_CRITICAL,
    UNMATCHED_ROUTINE,
    UNMATCHED_URGENT,
    W_DISTANCE,
    W_TYPE,
    CostWeights,
    build_cost_matrix,
    to_assignments,
)
from app.matching.distance import EARTH_RADIUS_KM
from app.matching.hungarian import solve_assignment
from app.matching.types import DonorSpec, PatientSpec

BACKEND_DIR = Path(__file__).resolve().parents[1]
INF = math.inf
TODAY = date(2026, 10, 17)
HOSPITAL = (33.8938, 35.5018)  # Beirut
KM_PER_DEGREE_LAT = EARTH_RADIUS_KM * math.pi / 180


def patient(
    blood_type: BloodType = BloodType.A_POS,
    urgency: Urgency = Urgency.URGENT,
    units: int = 1,
) -> PatientSpec:
    return PatientSpec(
        request_id=uuid.uuid4(),
        blood_type=blood_type,
        urgency=urgency,
        units_needed=units,
        hospital_lat=HOSPITAL[0],
        hospital_lon=HOSPITAL[1],
    )


def donor(
    blood_type: BloodType = BloodType.A_POS,
    km_north: float = 10.0,
    last_donation: date | None = None,
) -> DonorSpec:
    """Donor km_north kilometres due north of the hospital (exact along a meridian)."""
    return DonorSpec(
        donor_id=uuid.uuid4(),
        blood_type=blood_type,
        lat=HOSPITAL[0] + km_north / KM_PER_DEGREE_LAT,
        lon=HOSPITAL[1],
        last_donation=last_donation,
    )


def cost_of(p: PatientSpec, d: DonorSpec, **kwargs) -> float:
    return build_cost_matrix([p], [d], today=TODAY, **kwargs).matrix[0][0]


def test_incompatible_pair_is_inf():
    assert cost_of(patient(BloodType.O_NEG), donor(BloodType.A_POS)) == INF
    assert cost_of(patient(BloodType.A_POS), donor(BloodType.B_POS)) == INF


def test_donor_inside_cooldown_is_inf():
    d = donor(last_donation=TODAY - timedelta(days=COOLDOWN_DAYS - 1))
    assert cost_of(patient(), d) == INF


def test_donor_exactly_at_cooldown_boundary_is_allowed():
    d = donor(last_donation=TODAY - timedelta(days=COOLDOWN_DAYS))
    assert cost_of(patient(), d) < INF


def test_never_donated_is_eligible():
    assert cost_of(patient(), donor(last_donation=None)) < INF


def test_donor_beyond_radius_is_inf():
    assert cost_of(patient(), donor(km_north=MAX_RADIUS_KM + 1)) == INF
    assert cost_of(patient(), donor(km_north=MAX_RADIUS_KM - 1)) < INF


def test_identical_type_costs_less_than_compatible_different():
    p = patient(BloodType.A_POS)
    assert cost_of(p, donor(BloodType.A_POS)) < cost_of(p, donor(BloodType.A_NEG))


def test_o_neg_for_a_pos_costs_more_than_a_neg():
    p = patient(BloodType.A_POS)
    assert cost_of(p, donor(BloodType.O_NEG)) > cost_of(p, donor(BloodType.A_NEG))


def test_o_neg_for_o_neg_patient_is_not_penalised():
    p = patient(BloodType.O_NEG)
    assert cost_of(p, donor(BloodType.O_NEG)) == cost_of(patient(BloodType.A_POS), donor(BloodType.A_POS))


def test_recency_penalty_rises_for_recently_eligible_donors():
    p = patient()
    never = cost_of(p, donor(last_donation=None))
    just_eligible = cost_of(p, donor(last_donation=TODAY - timedelta(days=COOLDOWN_DAYS)))
    long_ago = cost_of(p, donor(last_donation=TODAY - timedelta(days=COOLDOWN_DAYS + 300)))
    assert long_ago == pytest.approx(never)
    assert just_eligible == pytest.approx(never + 0.1)  # w_recency * 1.0


def test_patient_needing_three_units_produces_three_rows():
    p = patient(units=3)
    donors = [donor(), donor(), donor()]
    cm = build_cost_matrix([p], donors, today=TODAY)
    assert len(cm.matrix) == 3
    assert cm.row_patients == (p, p, p)
    assert cm.dummy_start == 3
    assert all(len(row) == 3 + 3 for row in cm.matrix)


def test_zero_units_is_rejected():
    with pytest.raises(ValueError, match="at least 1"):
        build_cost_matrix([patient(units=0)], [donor()], today=TODAY)


def test_dummy_columns_are_priced_by_urgency_and_private_to_their_row():
    patients = [
        patient(urgency=Urgency.CRITICAL),
        patient(urgency=Urgency.URGENT),
        patient(urgency=Urgency.ROUTINE, units=2),
    ]
    cm = build_cost_matrix(patients, [donor(), donor()], today=TODAY)
    expected = [UNMATCHED_CRITICAL, UNMATCHED_URGENT, UNMATCHED_ROUTINE, UNMATCHED_ROUTINE]
    for i, row in enumerate(cm.matrix):
        dummies = row[cm.dummy_start:]
        assert dummies[i] == expected[i]
        assert all(cost == INF for j, cost in enumerate(dummies) if j != i)


def test_weights_can_be_overridden():
    weights = CostWeights(unmatched_critical=999.0, w_distance=0.0)
    cm = build_cost_matrix([patient(urgency=Urgency.CRITICAL)], [donor()], weights=weights, today=TODAY)
    assert cm.matrix[0][cm.dummy_start] == 999.0
    assert cm.matrix[0][0] == 0.0  # identical type, never donated, distance ignored


def test_breakeven_identical_vs_compatible_different_is_16_km():
    # The type penalty gap (0.4 - 0.0) * w_type must equal w_distance * extra / radius.
    crossover = W_TYPE * (TYPE_PENALTY_COMPATIBLE - TYPE_PENALTY_IDENTICAL) * MAX_RADIUS_KM / W_DISTANCE
    assert crossover == pytest.approx(16.0)

    p = patient(BloodType.A_POS)
    different = cost_of(p, donor(BloodType.A_NEG, km_north=5))
    assert cost_of(p, donor(BloodType.A_POS, km_north=5 + 15.9)) < different
    assert cost_of(p, donor(BloodType.A_POS, km_north=5 + 16.1)) > different


def test_breakeven_preserving_o_neg_is_40_km():
    crossover = W_TYPE * (TYPE_PENALTY_O_NEG_TO_OTHER - TYPE_PENALTY_IDENTICAL) * MAX_RADIUS_KM / W_DISTANCE
    assert crossover == pytest.approx(40.0)

    p = patient(BloodType.A_POS)
    o_neg = cost_of(p, donor(BloodType.O_NEG, km_north=5))
    assert cost_of(p, donor(BloodType.A_POS, km_north=5 + 39.9)) < o_neg
    assert cost_of(p, donor(BloodType.A_POS, km_north=5 + 40.1)) > o_neg


def test_to_assignments_maps_dummy_matches_to_none():
    unmatchable = patient(BloodType.O_NEG, urgency=Urgency.CRITICAL)  # no O- donor exists
    matchable = patient(BloodType.A_POS, urgency=Urgency.ROUTINE)
    a_pos = donor(BloodType.A_POS)
    cm = build_cost_matrix([unmatchable, matchable], [a_pos], today=TODAY)

    assignments = to_assignments(cm, solve_assignment(cm.matrix))

    by_request = {a.request_id: a for a in assignments}
    assert by_request[unmatchable.request_id].donor_id is None
    assert by_request[unmatchable.request_id].cost == UNMATCHED_CRITICAL
    assert by_request[matchable.request_id].donor_id == a_pos.donor_id
    assert by_request[matchable.request_id].cost == cm.matrix[1][0]


def test_import_does_not_load_database_layer():
    # Run in a fresh interpreter so modules imported by other tests don't leak in
    code = (
        "import sys\n"
        "import app.matching.cost\n"
        "banned = ('sqlalchemy', 'app.database', 'scipy', 'numpy')\n"
        "leaked = [m for m in banned if m in sys.modules]\n"
        "assert not leaked, leaked\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND_DIR, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
