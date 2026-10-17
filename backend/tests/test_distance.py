import subprocess
import sys
from pathlib import Path

import pytest

from app.matching.distance import haversine_km

BACKEND_DIR = Path(__file__).resolve().parents[1]

BEIRUT = (33.8938, 35.5018)
TRIPOLI = (34.4367, 35.8497)
BYBLOS = (34.1230, 35.6519)


def test_same_point_is_zero():
    assert haversine_km(*BEIRUT, *BEIRUT) == 0


def test_beirut_to_tripoli():
    assert haversine_km(*BEIRUT, *TRIPOLI) == pytest.approx(67, abs=2)


def test_beirut_to_byblos():
    assert haversine_km(*BEIRUT, *BYBLOS) == pytest.approx(29, abs=2)


def test_is_symmetric():
    assert haversine_km(*BEIRUT, *TRIPOLI) == haversine_km(*TRIPOLI, *BEIRUT)


def test_import_does_not_load_database_layer():
    # Run in a fresh interpreter so modules imported by other tests don't leak in
    code = (
        "import sys\n"
        "import app.matching.distance\n"
        "leaked = [m for m in ('sqlalchemy', 'app.database') if m in sys.modules]\n"
        "assert not leaked, leaked\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND_DIR, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
