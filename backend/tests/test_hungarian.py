import itertools
import math
import random
import subprocess
import sys
from pathlib import Path

import pytest

from app.matching.hungarian import assignment_cost, solve_assignment

BACKEND_DIR = Path(__file__).resolve().parents[1]
INF = math.inf


def brute_force_cost(cost_matrix: list[list[float]]) -> float:
    """Cheapest total over every permutation; only usable for tiny matrices."""
    n = len(cost_matrix)
    return min(
        sum(cost_matrix[i][perm[i]] for i in range(n))
        for perm in itertools.permutations(range(n))
    )


def test_one_by_one():
    assert solve_assignment([[7.5]]) == [(0, 0)]
    assert assignment_cost([[7.5]], [(0, 0)]) == 7.5


def test_hand_worked_three_by_three():
    cost = [
        [4, 1, 3],
        [2, 0, 5],
        [3, 2, 2],
    ]
    # All 3! = 6 assignments (column chosen for rows 0, 1, 2):
    #   (0,1,2): 4+0+2 = 6     (1,0,2): 1+2+2 = 5  <- unique optimum
    #   (0,2,1): 4+5+2 = 11    (1,2,0): 1+5+3 = 9
    #   (2,0,1): 3+2+2 = 7     (2,1,0): 3+0+3 = 6
    result = solve_assignment(cost)
    assert result == [(0, 1), (1, 0), (2, 2)]
    assert assignment_cost(cost, result) == 5


def test_beats_greedy_row_minimum():
    cost = [
        [1, 2],
        [1, 100],
    ]
    # Greedy takes row 0 -> col 0 (cost 1), forcing row 1 -> col 1 (cost 100): total 101.
    greedy = [(0, 0), (1, 1)]
    assert assignment_cost(cost, greedy) == 101

    result = solve_assignment(cost)
    assert result == [(0, 1), (1, 0)]
    assert assignment_cost(cost, result) == 3


def test_inf_entries_are_never_chosen():
    cost = [
        [INF, 2, 3],
        [4, INF, 1],
        [2, 5, INF],
    ]
    # Only two assignments avoid the diagonal: 2+1+2 = 5 and 3+4+5 = 12.
    result = solve_assignment(cost)
    assert all(cost[r][c] != INF for r, c in result)
    assert result == [(0, 1), (1, 2), (2, 0)]
    assert assignment_cost(cost, result) == 5


def test_cheap_pair_next_to_inf_is_avoided_when_it_would_force_inf():
    # Row 0 -> col 0 is the cheapest entry, but taking it leaves row 1 only an inf pair.
    cost = [
        [0, 10],
        [1, INF],
    ]
    assert solve_assignment(cost) == [(0, 1), (1, 0)]


def test_no_finite_matching_raises():
    # Rows 0 and 1 can both only use column 0.
    cost = [
        [1, INF],
        [2, INF],
    ]
    with pytest.raises(ValueError, match="No finite perfect matching"):
        solve_assignment(cost)


def test_all_negative_costs():
    cost = [
        [-5, -1],
        [-3, -4],
    ]
    # (0,0)+(1,1) = -9 beats (0,1)+(1,0) = -4
    result = solve_assignment(cost)
    assert result == [(0, 0), (1, 1)]
    assert assignment_cost(cost, result) == -9


def test_shifting_by_a_negative_constant_keeps_the_same_assignment():
    base = [
        [4, 1, 3],
        [2, 0, 5],
        [3, 2, 2],
    ]
    shifted = [[x - 10 for x in row] for row in base]
    result = solve_assignment(shifted)
    assert result == solve_assignment(base)
    assert assignment_cost(shifted, result) == 5 - 3 * 10


def test_mixed_sign_costs():
    cost = [
        [-2, 3, 0],
        [4, -1, 2],
        [1, 5, -3],
    ]
    result = solve_assignment(cost)
    assert result == [(0, 0), (1, 1), (2, 2)]
    assert assignment_cost(cost, result) == -6


@pytest.mark.parametrize("seed", range(40))
def test_matches_brute_force_on_random_small_matrices(seed):
    rng = random.Random(seed)
    n = rng.randint(1, 6)
    cost = [
        [INF if rng.random() < 0.15 else rng.uniform(-50, 50) for _ in range(n)]
        for _ in range(n)
    ]
    best = brute_force_cost(cost)
    if best == INF:
        with pytest.raises(ValueError):
            solve_assignment(cost)
        return

    result = solve_assignment(cost)
    assert sorted(r for r, _ in result) == list(range(n))
    assert sorted(c for _, c in result) == list(range(n))
    assert assignment_cost(cost, result) == pytest.approx(best)


@pytest.mark.parametrize(
    "cost, message",
    [
        ([], "empty"),
        ([[]], "square"),
        ([[1, 2]], "square"),
        ([[1, 2], [3, 4], [5, 6]], "square"),
        ([[1, 2], [3]], "differing lengths"),
        ([[1, math.nan], [3, 4]], "nan"),
        ([[1, -INF], [3, 4]], "-inf"),
    ],
)
def test_invalid_input_raises(cost, message):
    with pytest.raises(ValueError, match=message):
        solve_assignment(cost)


def test_import_does_not_load_heavy_or_database_modules():
    # Run in a fresh interpreter so modules imported by other tests don't leak in
    code = (
        "import sys\n"
        "import app.matching.hungarian\n"
        "banned = ('scipy', 'numpy', 'sqlalchemy', 'app.database')\n"
        "leaked = [m for m in banned if m in sys.modules]\n"
        "assert not leaked, leaked\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND_DIR, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
