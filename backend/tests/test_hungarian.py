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
        ([[]], "no columns"),
        ([[], []], "no columns"),
        ([[1, 2], [3]], "differing lengths"),
        ([[1], [2, 3]], "differing lengths"),
        ([[1, math.nan], [3, 4]], "nan"),
        ([[1, -INF], [3, 4]], "-inf"),
    ],
)
def test_invalid_input_raises(cost, message):
    with pytest.raises(ValueError, match=message):
        solve_assignment(cost)


def brute_force_rect_cost(cost_matrix: list[list[float]]) -> float:
    """Cheapest total over every matching of size min(m, n); tiny matrices only."""
    m, n = len(cost_matrix), len(cost_matrix[0])
    if m <= n:
        return min(
            sum(cost_matrix[i][cols[i]] for i in range(m))
            for cols in itertools.permutations(range(n), m)
        )
    return min(
        sum(cost_matrix[rows[j]][j] for j in range(n))
        for rows in itertools.permutations(range(m), n)
    )


def assert_valid_rect_matching(cost_matrix, result) -> None:
    """Size min(m, n), indices in bounds, no row or column used twice, sorted by row."""
    m, n = len(cost_matrix), len(cost_matrix[0])
    rows = [r for r, _ in result]
    cols = [c for _, c in result]
    assert len(result) == min(m, n)
    assert all(0 <= r < m for r in rows) and all(0 <= c < n for c in cols)
    assert len(set(rows)) == len(rows) and len(set(cols)) == len(cols)
    assert rows == sorted(rows)


def test_wide_matrix_assigns_every_row():
    cost = [
        [9, 2, 7, 8, 6],
        [6, 4, 3, 7, 5],
        [5, 8, 1, 8, 4],
    ]
    result = solve_assignment(cost)
    assert_valid_rect_matching(cost, result)
    assert [r for r, _ in result] == [0, 1, 2]
    assert len({c for _, c in result}) == 3
    # Column 2 is cheapest for both rows 1 and 2. Giving it to row 1 (3) leaves row 2
    # column 4 (4): 2 + 3 + 4 = 9. Giving it to row 2 (1) leaves row 1 column 4 (5):
    # 2 + 5 + 1 = 8, which is optimal.
    assert result == [(0, 1), (1, 4), (2, 2)]
    assert assignment_cost(cost, result) == 8 == brute_force_rect_cost(cost)


def test_tall_matrix_assigns_exactly_min_dimension_rows():
    cost = [
        [9, 2, 7],
        [6, 4, 3],
        [5, 8, 1],
        [1, 7, 9],
        [8, 9, 8],
    ]
    result = solve_assignment(cost)
    assert_valid_rect_matching(cost, result)
    assert len(result) == 3
    # Cheapest per column without conflict: row 3 -> col 0 (1), row 0 -> col 1 (2),
    # row 2 -> col 2 (1). Rows 1 and 4 are dropped.
    assert result == [(0, 1), (2, 2), (3, 0)]
    assert assignment_cost(cost, result) == 4 == brute_force_rect_cost(cost)


def test_rectangular_beats_greedy_row_minimum():
    cost = [
        [1, 2, 50, 60],
        [1, 50, 50, 60],
    ]
    # Greedy: row 0 -> col 0 (1), then row 1's cheapest free column is col 1 or 2 (50).
    greedy = [(0, 0), (1, 1)]
    assert assignment_cost(cost, greedy) == 51

    result = solve_assignment(cost)
    assert result == [(0, 1), (1, 0)]
    assert assignment_cost(cost, result) == 3


def test_tall_drops_rows_by_cost_alone():
    # Row 1 is far cheaper everywhere, so row 0 is dropped even though it comes first.
    # Callers who need a particular row kept must encode that in the costs.
    cost = [
        [10],
        [1],
    ]
    assert solve_assignment(cost) == [(1, 0)]


def test_wide_matrix_with_inf_avoids_forbidden_pairs():
    cost = [
        [1, INF, 3, INF],
        [INF, INF, 2, 4],
        [2, 5, INF, INF],
    ]
    result = solve_assignment(cost)
    assert_valid_rect_matching(cost, result)
    assert all(cost[r][c] != INF for r, c in result)
    assert assignment_cost(cost, result) == brute_force_rect_cost(cost)


def test_tall_matrix_drops_a_row_with_only_forbidden_pairs():
    cost = [
        [INF, INF],
        [3, 1],
        [2, 4],
    ]
    result = solve_assignment(cost)
    assert all(cost[r][c] != INF for r, c in result)
    assert result == [(1, 1), (2, 0)]


@pytest.mark.parametrize(
    "cost, dimension",
    [
        ([[1, INF, INF], [2, INF, INF]], "rows"),  # wide: both rows need column 0
        ([[INF, 1], [INF, 2], [INF, 3]], "columns"),  # tall: column 0 cannot be filled
    ],
)
def test_rectangular_without_finite_matching_raises(cost, dimension):
    with pytest.raises(ValueError, match=f"No finite matching of size 2 .* {dimension}"):
        solve_assignment(cost)


@pytest.mark.parametrize("seed", range(60))
def test_random_rectangular_shapes_stay_in_bounds_and_are_optimal(seed):
    rng = random.Random(1000 + seed)
    m, n = rng.randint(1, 6), rng.randint(1, 6)
    cost = [
        [INF if rng.random() < 0.15 else rng.uniform(-50, 50) for _ in range(n)]
        for _ in range(m)
    ]
    best = brute_force_rect_cost(cost)
    if best == INF:
        with pytest.raises(ValueError):
            solve_assignment(cost)
        return

    result = solve_assignment(cost)
    assert_valid_rect_matching(cost, result)
    assert all(cost[r][c] != INF for r, c in result)
    assert assignment_cost(cost, result) == pytest.approx(best)


def test_wide_and_tall_agree_on_transposed_matrix():
    rng = random.Random(7)
    cost = [[rng.uniform(0, 10) for _ in range(7)] for _ in range(4)]
    transposed = [list(col) for col in zip(*cost)]
    assert assignment_cost(cost, solve_assignment(cost)) == pytest.approx(
        assignment_cost(transposed, solve_assignment(transposed))
    )


def test_square_results_unchanged_by_rectangular_support():
    # Fixed expectations recorded from the square-only implementation.
    assert solve_assignment([[4, 1, 3], [2, 0, 5], [3, 2, 2]]) == [(0, 1), (1, 0), (2, 2)]
    assert solve_assignment([[1, 2], [1, 100]]) == [(0, 1), (1, 0)]
    with pytest.raises(ValueError, match="No finite perfect matching exists"):
        solve_assignment([[1, INF], [2, INF]])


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
