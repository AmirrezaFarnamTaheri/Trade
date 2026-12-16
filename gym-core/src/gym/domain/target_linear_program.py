"""Bounded two-phase simplex for the target planner's linear relaxations."""

from operator import itemgetter

_PIVOT_TOLERANCE = 1e-12


class TargetLinearProgramError(ArithmeticError):
    pass


class _Tableau:
    def __init__(self, objective, rows, pivot_limit):
        decisions = len(objective)
        constraints = len(rows)
        self.structural_width = decisions + constraints
        self.width = self.structural_width + sum(bound < 0 for _, bound in rows)
        self.pivots_left = pivot_limit
        self.rows = []
        self.basis = []
        artificial = self.structural_width
        for i, (coefficients, bound) in enumerate(rows):
            sign = -1 if bound < 0 else 1
            row = [sign * value for value in coefficients] + [0.0] * (self.width - decisions) + [abs(bound)]
            slack = decisions + i
            row[slack] = sign
            basic = slack
            if sign < 0:
                row[artificial] = 1.0
                basic = artificial
                artificial += 1
            self.rows.append(row)
            self.basis.append(basic)
        self._basic_set = set(self.basis)
        self.cost = []

    def objective(self, coefficients):
        self.cost = [-value for value in coefficients] + [0.0]
        for row, basic in zip(self.rows, self.basis, strict=True):
            price = coefficients[basic]
            if price:
                self.cost = [value + price * entry for value, entry in zip(self.cost, row, strict=True)]

    def pivot(self, row_idx, column):
        if self.pivots_left <= 0:
            raise TargetLinearProgramError("LINEAR_PIVOT_LIMIT")
        self.pivots_left -= 1
        leading = self.rows[row_idx][column]
        pivot_row = [value / leading for value in self.rows[row_idx]]
        pivot_row[column] = 1.0
        nonzero = [(j, value) for j, value in enumerate(pivot_row) if value]
        for i, row in enumerate(self.rows):
            if i != row_idx:
                coef = row[column]
                if coef:
                    for j, value in nonzero:
                        row[j] -= coef * value
                    row[column] = 0.0
        coef = self.cost[column]
        if coef:
            for j, value in nonzero:
                self.cost[j] -= coef * value
            self.cost[column] = 0.0
        self.rows[row_idx] = pivot_row
        self._basic_set.discard(self.basis[row_idx])
        self.basis[row_idx] = column
        self._basic_set.add(column)

    def optimize(self, enter_width):
        basic = self._basic_set
        while True:
            # Bland's rule makes the pivot sequence deterministic at degenerate vertices.
            entering = next((j for j in range(enter_width) if j not in basic and self.cost[j] < -_PIVOT_TOLERANCE), None)
            if entering is None:
                return
            eligible = [(max(0.0, row[-1]) / row[entering], self.basis[i], i)
                        for i, row in enumerate(self.rows) if row[entering] > _PIVOT_TOLERANCE]
            if not eligible:
                raise TargetLinearProgramError("UNBOUNDED_LINEAR_RELAXATION")
            self.pivot(min(eligible)[2], entering)

    def remove_artificial_basics(self):
        basic = self._basic_set
        for i, current in enumerate(self.basis):
            if current < self.structural_width:
                continue
            row = self.rows[i]
            column = next((j for j in range(self.structural_width)
                           if j not in basic and abs(row[j]) > _PIVOT_TOLERANCE), None)
            # A row with no structural pivot is redundant. Its zero artificial
            # basic remains fixed because entering variables are structural.
            if column is not None:
                row[-1] = 0.0  # Phase I proved this artificial basic is zero.
                self.pivot(i, column)

    def append(self, coefficients, bound):
        column = self.width
        self.width += 1
        for row in (*self.rows, self.cost):
            row.insert(column, 0.0)
        row = [*coefficients, *([0.0] * (column - len(coefficients))), 1.0, bound]
        for basic, previous in zip(self.basis, self.rows, strict=True):
            if row[basic]:
                row = _eliminate(row, previous, basic)
        self.rows.append(row)
        self.basis.append(column)
        self._basic_set.add(column)
        return column

    def restore_feasibility(self, structural_columns):
        basic = self._basic_set
        while True:
            violated = [(b, i) for i, (b, row) in enumerate(zip(self.basis, self.rows, strict=True))
                        if row[-1] < -_PIVOT_TOLERANCE]
            if not violated:
                return
            leaving = min(violated)[1]
            row = self.rows[leaving]
            eligible = [(max(0.0, self.cost[j]) / -row[j], j) for j in structural_columns
                        if j not in basic and row[j] < -_PIVOT_TOLERANCE]
            if not eligible:
                raise TargetLinearProgramError("INFEASIBLE_TARGET_CONSTRAINTS")
            self.pivot(leaving, min(eligible)[1])


def _eliminate(row, pivot, column):
    coefficient = row[column]
    for j, value in enumerate(pivot):
        if value:
            row[j] -= coefficient * value
    row[column] = 0.0
    return row


class TargetRelaxationLP:
    """Maximize c*x subject to A*x<=b and x>=0, reusing the basis as cuts arrive."""

    def __init__(self, objective, rows, *, pivot_limit):
        self.objective = objective
        self.pivot_limit = pivot_limit
        self.tableau = tableau = _Tableau(objective, rows, pivot_limit)
        if tableau.width > tableau.structural_width:
            phase_one = [0.0] * tableau.structural_width + [-1.0] * (tableau.width - tableau.structural_width)
            tableau.objective(phase_one)
            tableau.optimize(tableau.width)
            if tableau.cost[-1] < -1e-9:
                raise TargetLinearProgramError("INFEASIBLE_TARGET_CONSTRAINTS")
            tableau.remove_artificial_basics()
        tableau.objective([*objective, *([0.0] * (tableau.width - len(objective)))])
        tableau.optimize(tableau.structural_width)
        self.slacks = list(range(len(objective), tableau.structural_width))

    def add_constraint(self, coefficients, bound):
        self.slacks.append(self.tableau.append(coefficients, bound))
        self.tableau.pivots_left = self.pivot_limit
        self.tableau.restore_feasibility((*range(len(self.objective)), *self.slacks))

    def prune_inactive(self, eligible_indices):
        """Remove relaxed constraints whose own slack is positive and basic."""
        tableau = self.tableau
        positive = {basic for basic, row in zip(tableau.basis, tableau.rows, strict=True) if row[-1] > _PIVOT_TOLERANCE}
        indices = {i for i in eligible_indices if self.slacks[i] in positive}
        if not indices:
            return indices
        removed = {self.slacks[i] for i in indices}
        kept_columns = [column for column in range(tableau.width) if column not in removed]
        new_index = {column: index for index, column in enumerate(kept_columns)}
        kept_rows = [(basic, row) for basic, row in zip(tableau.basis, tableau.rows, strict=True) if basic not in removed]
        gather = itemgetter(*kept_columns, -1)
        tableau.rows = [list(gather(row)) for _, row in kept_rows]
        tableau.basis = [new_index[basic] for basic, _ in kept_rows]
        tableau._basic_set = set(tableau.basis)
        tableau.cost = list(gather(tableau.cost))
        tableau.width = len(kept_columns)
        self.slacks = [new_index[column] for column in self.slacks if column not in removed]
        return indices

    def solution(self):
        values = [0.0] * len(self.objective)
        for row, column in zip(self.tableau.rows, self.tableau.basis, strict=True):
            if column < len(self.objective):
                values[column] = max(0.0, row[-1])
        prices = tuple(self.tableau.cost[column] for column in self.slacks)
        return tuple(values), prices
