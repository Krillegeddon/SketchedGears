"""Evaluate scalar inputs without UnitsManager's default-distance fallback.

ValueCommandInput uses an empty unit for scalar fields, but UnitsManager can
interpret an empty unit as the document's default distance. For scalar queries,
attach one explicit centimetre: a dimensionless expression becomes a length
whose value in Fusion's internal centimetres equals the original scalar. A
length or angle expression then fails dimensional validation instead of being
silently accepted as a tooth count. Source expressions are never rewritten.
"""


import math


def _query(expression, unit):
    if not unit:
        return f'({expression}) * (1 cm)', 'cm'
    return expression, unit


def is_valid_expression(units, expression, unit):
    expression, unit = _query(expression, unit)
    return units.isValidExpression(expression, unit)


def evaluate_expression(units, expression, unit):
    scalar = not unit
    expression, unit = _query(expression, unit)
    value = units.evaluateExpression(expression, unit)
    # Fusion parameter expressions can return 11.999999999999998 for 12.
    # All scalar inputs in this add-in are counts. Normalize only numerical
    # noise around an integer; keep genuine fractions for range validation.
    if scalar and math.isfinite(value):
        nearest = round(value)
        if math.isclose(value, nearest, rel_tol=0, abs_tol=1e-8):
            return nearest
    return value
