import subprocess
import sys
from pathlib import Path

import pytest

from app.core.enums import BloodType
from app.matching.compatibility import can_donate, compatible_donors

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Standard red-cell compatibility chart, written out by hand.
# Rows are patients, columns are donors, in the order of COLUMNS; "1" means compatible.
COLUMNS = ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]
CHART = {
    "O-":  "1 0 0 0 0 0 0 0",
    "O+":  "1 1 0 0 0 0 0 0",
    "A-":  "1 0 1 0 0 0 0 0",
    "A+":  "1 1 1 1 0 0 0 0",
    "B-":  "1 0 0 0 1 0 0 0",
    "B+":  "1 1 0 0 1 1 0 0",
    "AB-": "1 0 1 0 1 0 1 0",
    "AB+": "1 1 1 1 1 1 1 1",
}
EXPECTED = [
    (BloodType(donor), BloodType(patient), flag == "1")
    for patient, row in CHART.items()
    for donor, flag in zip(COLUMNS, row.split())
]


def test_chart_covers_all_64_combinations():
    assert len(EXPECTED) == 64
    assert len({(d, p) for d, p, _ in EXPECTED}) == 64


@pytest.mark.parametrize("donor, patient, expected", EXPECTED)
def test_can_donate_matches_chart(donor, patient, expected):
    assert can_donate(donor, patient) is expected


@pytest.mark.parametrize("patient", list(BloodType))
def test_compatible_donors_agrees_with_can_donate(patient):
    assert compatible_donors(patient) == {d for d in BloodType if can_donate(d, patient)}


def test_o_neg_is_universal_donor():
    assert all(can_donate(BloodType.O_NEG, p) for p in BloodType)


def test_ab_pos_is_universal_recipient():
    assert compatible_donors(BloodType.AB_POS) == frozenset(BloodType)


def test_o_neg_receives_only_o_neg():
    assert compatible_donors(BloodType.O_NEG) == frozenset({BloodType.O_NEG})


def test_ab_pos_donates_only_to_ab_pos():
    assert {p for p in BloodType if can_donate(BloodType.AB_POS, p)} == {BloodType.AB_POS}


@pytest.mark.parametrize("blood_type", list(BloodType))
def test_every_type_is_compatible_with_itself(blood_type):
    assert can_donate(blood_type, blood_type)


def test_import_does_not_load_database_layer():
    # Run in a fresh interpreter so modules imported by other tests don't leak in
    code = (
        "import sys\n"
        "import app.matching.compatibility\n"
        "leaked = [m for m in ('sqlalchemy', 'app.database') if m in sys.modules]\n"
        "assert not leaked, leaked\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND_DIR, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
