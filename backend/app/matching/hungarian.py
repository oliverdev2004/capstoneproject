"""Hungarian algorithm (Kuhn-Munkres) for the assignment problem, O(n^3).
Rectangular matrices are padded to square with zero-cost dummy rows or columns."""

import math

INF = math.inf


def _validate(cost_matrix: list[list[float]]) -> tuple[int, int]:
    """Check the matrix is non-empty, rectangular and free of NaN/-inf; return (m, n)."""
    m = len(cost_matrix)
    if m == 0:
        raise ValueError("Cost matrix is empty")
    n = len(cost_matrix[0])
    for i, row in enumerate(cost_matrix):
        if len(row) != n:
            raise ValueError(
                f"Cost matrix rows have differing lengths: row 0 has "
                f"{n} entries, row {i} has {len(row)}"
            )
    if n == 0:
        raise ValueError("Cost matrix has no columns")
    for i, row in enumerate(cost_matrix):
        for j, value in enumerate(row):
            if math.isnan(value) or value == -INF:
                raise ValueError(f"Cost matrix entry ({i}, {j}) is {value}; must be finite or +inf")
    return m, n


def solve_assignment(cost_matrix: list[list[float]]) -> list[tuple[int, int]]:
    """Return a minimum-cost matching of size min(m, n) as (row, column) pairs sorted by row.
    Infinite entries are forbidden; raises ValueError if the matrix is invalid or infeasible."""
    m, n = _validate(cost_matrix)
    size = max(m, n)
    # Pad to square with zero-cost cells; this does not change the optimal matching.
    padded = [list(row) + [0.0] * (size - n) for row in cost_matrix]
    padded += [[0.0] * size for _ in range(size - m)]

    try:
        pairs = _solve_square(padded, size)
    except ValueError:
        if m == n:
            raise
        raise ValueError(
            f"No finite matching of size {min(m, n)} exists: the inf entries leave "
            f"some {'columns' if m > n else 'rows'} with no feasible assignment"
        ) from None
    return [(row, col) for row, col in pairs if row < m and col < n]


def _solve_square(cost_matrix: list[list[float]], n: int) -> list[tuple[int, int]]:
    """Minimum-cost perfect matching of a validated n x n matrix, sorted by row."""
    # Dual potentials for rows (u) and columns (v), all starting at 0.
    u = [0.0] * (n + 1)
    v = [0.0] * (n + 1)
    row_of_col = [0] * (n + 1)  # 0 means the column is free
    prev_col = [0] * (n + 1)

    for new_row in range(1, n + 1):
        row_of_col[0] = new_row
        current_col = 0
        # slack[j] is the shortest reduced-cost distance from new_row to column j
        # through the tree so far; prev_col[j] remembers where that path came from.
        slack = [INF] * (n + 1)
        in_tree = [False] * (n + 1)

        # Dijkstra-style search on reduced costs until a free column is reached.
        while True:
            in_tree[current_col] = True
            tree_row = row_of_col[current_col]
            delta = INF
            next_col = 0
            for col in range(1, n + 1):
                if in_tree[col]:
                    continue
                reduced = cost_matrix[tree_row - 1][col - 1] - u[tree_row] - v[col]
                if reduced < slack[col]:
                    slack[col] = reduced
                    prev_col[col] = current_col
                if slack[col] < delta:
                    delta = slack[col]
                    next_col = col

            if delta == INF:
                raise ValueError(
                    "No finite perfect matching exists: the inf entries leave some "
                    "rows with no feasible assignment"
                )

            # Update potentials so the edge into next_col becomes tight.
            for col in range(n + 1):
                if in_tree[col]:
                    u[row_of_col[col]] += delta
                    v[col] -= delta
                else:
                    slack[col] -= delta

            current_col = next_col
            if row_of_col[current_col] == 0:
                break

        # Augmentation: walk the path back to the virtual column, moving each row one
        # column along it. The matching grows by one and every matched pair stays tight.
        while current_col != 0:
            previous = prev_col[current_col]
            row_of_col[current_col] = row_of_col[previous]
            current_col = previous

    return sorted((row_of_col[col] - 1, col - 1) for col in range(1, n + 1))


def assignment_cost(cost_matrix: list[list[float]], assignment: list[tuple[int, int]]) -> float:
    """Sum of cost_matrix[row][col] over every (row, col) pair in the assignment."""
    return float(sum(cost_matrix[row][col] for row, col in assignment))
