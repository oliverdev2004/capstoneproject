"""Hungarian algorithm (Kuhn-Munkres) for the linear assignment problem.

Uses the shortest-augmenting-path formulation with dual potentials (Jonker-Volgenant
style), which runs in O(n^3). Rectangular matrices are padded to square with
zero-cost dummy rows or columns, so n is the larger dimension.

Each row i has a potential u[i] and each column j a potential v[j], kept so that
u[i] + v[j] <= C[i][j] for every inserted row. The reduced cost C[i][j] - u[i] - v[j]
is then never negative, and a matching that uses only zero-reduced-cost ("tight")
pairs costs exactly sum(u) + sum(v). By LP duality that sum is a lower bound on every
perfect matching, so such a matching is optimal.

Rows and columns are 1-based internally. Column 0 is a virtual column that holds the
row being inserted, so the search can treat that row like any other matched row.
"""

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

    cost_matrix is m x n; m and n may differ. Entries equal to float('inf') mark
    forbidden pairs and are never chosen.

    When m > n, m - n rows are left unassigned; when m < n, n - m columns go unused.
    Which ones are left out is decided purely by total cost, so the cheapest overall
    matching wins regardless of which rows it drops. A caller who needs to control
    which rows are dropped (for example by medical urgency) must say so in the cost
    matrix itself, e.g. by adding explicit "unassigned" columns carrying the right
    penalty for each row, rather than relying on this function's internal padding.

    Raises ValueError if the matrix is empty, has no columns, is ragged, contains NaN
    or -inf, or if no matching of size min(m, n) using only finite entries exists.
    """
    m, n = _validate(cost_matrix)
    size = max(m, n)
    # Dummy cells cost 0, so every perfect matching of the padded matrix restricts to a
    # size-min(m, n) matching of the original with the same cost, and every such
    # matching extends back. The padded optimum restricted to real cells is optimal.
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
    # Initialisation: all potentials start at 0, which is fine even for negative costs.
    # Feasibility is only needed for rows already inserted, and the first update in a
    # new row's search raises its potential by that row's smallest reduced cost.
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

        # Augmenting path search: a Dijkstra-style search on reduced costs that adds
        # the nearest column to the tree each step. Only new_row - 1 columns are
        # matched, so a free column is reached within new_row steps, giving O(n^2)
        # per row. If the nearest column is infinitely far, only forbidden pairs remain.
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

            # Potential update: raising tree rows and lowering tree columns by delta
            # leaves pairs inside the tree tight, and lowers reduced costs from tree rows
            # to outside columns by delta. Since delta is the smallest such slack, none
            # goes negative and the edge into next_col becomes tight.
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
