"""Cross-check app.matching.hungarian against SciPy's linear_sum_assignment.

SciPy is a test-only dependency used as a known-correct oracle. Only total costs are
compared, because ties allow several different assignments to be equally optimal.

Every case is built from its own seeded Random, so a failure can be reproduced from
the test id alone, and the failure message prints the offending matrix.
"""

import math
import random

import numpy as np
import pytest
from scipy.optimize import linear_sum_assignment

from app.matching.hungarian import assignment_cost, solve_assignment

INF = math.inf
BASE_SEED = 20261017
MAX_SIZE = 12
KINDS = ("int", "float", "ties", "negative")


def make_matrix(rng: random.Random, n: int, kind: str) -> list[list[float]]:
    """Random n x n matrix of the given kind."""
    if kind == "int":
        return [[rng.randint(0, 100) for _ in range(n)] for _ in range(n)]
    if kind == "float":
        return [[rng.uniform(0, 1000) for _ in range(n)] for _ in range(n)]
    if kind == "ties":
        # Only three distinct values, so many assignments share the optimal cost.
        return [[rng.choice((1, 2, 3)) for _ in range(n)] for _ in range(n)]
    if kind == "negative":
        return [[rng.uniform(-500, 500) for _ in range(n)] for _ in range(n)]
    raise ValueError(kind)


def with_scattered_inf(
    rng: random.Random, matrix: list[list[float]], density: float
) -> list[list[float]]:
    """Copy of matrix with inf scattered off a random permutation kept finite.

    Keeping one random permutation finite guarantees a perfect matching still exists.
    """
    n = len(matrix)
    keep = rng.sample(range(n), n)
    return [
        [
            INF if col != keep[row] and rng.random() < density else matrix[row][col]
            for col in range(n)
        ]
        for row in range(n)
    ]


def format_matrix(matrix: list[list[float]]) -> str:
    return "\n".join("  [" + ", ".join(f"{x!r}" for x in row) + "]" for row in matrix)


def assert_matches_scipy(matrix: list[list[float]]) -> None:
    """Assert our optimal cost equals SciPy's, printing the matrix on failure."""
    n = len(matrix)
    rows, cols = linear_sum_assignment(np.array(matrix, dtype=float))
    expected = float(sum(matrix[r][c] for r, c in zip(rows, cols)))

    result = solve_assignment(matrix)
    actual = assignment_cost(matrix, result)

    detail = (
        f"\n{n}x{n} matrix:\n{format_matrix(matrix)}\n"
        f"ours:  cost={actual!r} assignment={result}\n"
        f"scipy: cost={expected!r} assignment={list(zip(rows.tolist(), cols.tolist()))}"
    )
    assert sorted(r for r, _ in result) == list(range(n)), "rows not a permutation" + detail
    assert sorted(c for _, c in result) == list(range(n)), "cols not a permutation" + detail
    assert all(matrix[r][c] != INF for r, c in result), "chose a forbidden pair" + detail
    assert actual == pytest.approx(expected, rel=1e-9, abs=1e-9), detail


# 1000 cases cycling through every size 1..12 and, for each block of sizes, one kind,
# so every (size, kind) combination appears about 20 times.
RANDOM_CASES = [
    (i, i % MAX_SIZE + 1, KINDS[(i // MAX_SIZE) % len(KINDS)]) for i in range(1000)
]


@pytest.mark.parametrize(
    "case, n, kind", RANDOM_CASES, ids=[f"case{i}-{k}-{n}x{n}" for i, n, k in RANDOM_CASES]
)
def test_random_matrices_match_scipy(case, n, kind):
    rng = random.Random(BASE_SEED + case)
    assert_matches_scipy(make_matrix(rng, n, kind))


INF_CASES = [
    (i, i % MAX_SIZE + 1, KINDS[(i // MAX_SIZE) % len(KINDS)]) for i in range(50)
]


@pytest.mark.parametrize(
    "case, n, kind", INF_CASES, ids=[f"inf{i}-{k}-{n}x{n}" for i, n, k in INF_CASES]
)
def test_matrices_with_inf_match_scipy(case, n, kind):
    rng = random.Random(BASE_SEED + 10_000 + case)
    matrix = with_scattered_inf(rng, make_matrix(rng, n, kind), density=rng.uniform(0.2, 0.6))
    assert_matches_scipy(matrix)


@pytest.mark.parametrize(
    "n, kind", [(100, "float"), (100, "negative"), (200, "int"), (200, "ties")]
)
def test_large_matrices_match_scipy(n, kind):
    rng = random.Random(BASE_SEED + 20_000 + n)
    assert_matches_scipy(make_matrix(rng, n, kind))
