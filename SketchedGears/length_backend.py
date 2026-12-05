"""Apply a single native length dimension; no helper geometry or solver graph."""
import adsk.fusion
from .line_dimension import check_line, _length_dimension

DISTANCE_GROUP = 'SketchedGearsTimingDistance'  # Recognize existing native setups only.
from .length_geometry import centre_distance, length_expression


def constrain_length(design, sketch, line, values, expressions):
    """Run within a Fusion command execute transaction for native undo/rollback."""
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError('Enable Capture Design History first.')
    check_line(sketch, line)
    if line.attributes.itemByName(DISTANCE_GROUP, 'definition'):
        raise ValueError('This line is already controlled by Timing Distance Line. Choose an ordinary sketch line.')
    result = centre_distance(values)
    sources = dict(expressions)
    sources['pitch'] = design.unitsManager.standardizeExpression(sources['pitch'], 'mm')
    if not sources['pitch']:
        raise ValueError('Enter a valid length expression for Pitch.')
    if 'adjustment' in sources:
        sources['adjustment'] = design.unitsManager.standardizeExpression(sources['adjustment'], 'mm')
        if not sources['adjustment']:
            raise ValueError('Enter a valid length expression for Length Adjustment.')
    formula = length_expression(sources)
    dimension = _length_dimension(sketch, line)
    if dimension is None or dimension.parameter is None:
        raise RuntimeError('Fusion could not create the line length dimension. Check its constraints.')
    dimension.parameter.expression = formula
    return result
