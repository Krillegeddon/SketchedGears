"""Native, persistent Fusion sketch creation. Must run inside Fusion."""

import json

import adsk.core
import adsk.fusion

from .geometry import build_tooth_from_inputs, build_legacy_tooth_from_inputs, InlineExpressions, INPUT_KEYS, LEGACY_INPUT_KEYS, Parameter, substitute_identifiers
from .naming import next_gear_name, validate_gear_name


from .identity import ATTRIBUTE_GROUP
from .sketch_compute import batched_sketch_compute


def _helper_points(tooth):
    return [(tooth.name("corner_x"), tooth.name("corner_y")),
            (tooth.name("root_cx"), tooth.name("root_cy"))]


def _coordinate_point(sketch, center, names, xy, compiler):
    origin = center.geometry
    x, y = xy
    position = adsk.core.Point3D.create(origin.x + x, origin.y + y, 0)
    point = sketch.sketchPoints.add(position)
    orientations = adsk.fusion.DimensionOrientations
    for name, orientation in zip(names, (orientations.HorizontalDimensionOrientation,
                                         orientations.VerticalDimensionOrientation)):
        dimension = sketch.sketchDimensions.addDistanceDimension(center, point, orientation, position)
        if not dimension or not dimension.parameter:
            raise RuntimeError("Fusion could not create a driving sketch dimension.")
        dimension.parameter.expression = compiler.expression(name)
        compiler.bind(name, dimension.parameter.name)
    return point


def next_prefix(design):
    return next_gear_name(p.name for p in design.allParameters)


def create_input_parameters(design, shape, expressions, input_keys=INPUT_KEYS):
    for spec in shape.parameters[:len(input_keys)]:
        expression = expressions.get(spec.name.removeprefix(shape.prefix + "_"), spec.expression)
        parameter = design.userParameters.add(
            spec.name, adsk.core.ValueInput.createByString(expression), spec.unit,"SketchedGears input")
        if not parameter:
            raise RuntimeError(f"Fusion could not create parameter {spec.name}.")
        parameter.isFavorite = True


def prepare_inputs(design,sketch,anchor,shape,expressions,input_keys=INPUT_KEYS,local_inputs=True):
    if local_inputs:
        from .sketch_storage import create_sketch_inputs
        return create_sketch_inputs(design,sketch,anchor,shape,expressions,input_keys)
    # Explicit legacy mode for regression scripts and old public API callers.
    create_input_parameters(design,shape,expressions,input_keys)
    return InlineExpressions(shape.parameters,[shape.name(k) for k in input_keys]),None


@batched_sketch_compute
def create_gear(design, sketch, center, values, expressions, name=None, *, local_inputs=True):
    """Called only in a command execute transaction (Fusion rolls back failures)."""
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError("Enable Capture Design History before creating a SketchedGears gear.")
    if center.parentSketch != sketch:
        raise ValueError("Select a point in the active sketch.")
    if abs(center.geometry.z) > 1e-6:
        raise ValueError("Select a center point on the sketch plane.")
    if not hasattr(sketch.geometricConstraints, "createCircularPatternInput"):
        raise ValueError("This Fusion version does not support circular sketch patterns through the API.")

    prefix = next_prefix(design) if name is None else validate_gear_name(
        name, (p.name for p in design.allParameters))
    tooth = build_tooth_from_inputs(values, prefix=prefix)
    compiler,records = prepare_inputs(design,sketch,center,tooth,expressions,local_inputs=local_inputs)

    origin = center.geometry
    dimensions = sketch.sketchDimensions
    points = {}

    def point(names):
        if names in points:
            return points[names]
        # All offsets in the master sector are positive. This avoids relying on
        # signed distance dimensions and keeps its orientation stable on resize.
        result = _coordinate_point(sketch, center, names, tooth.xy(names), compiler)
        points[names] = result
        return result

    # Two construction points share the root corner and fillet centre calculations
    # through their ordinary coordinate dimensions. They create no User Parameters.
    helpers = _helper_points(tooth)
    order = {spec.name: i for i, spec in enumerate(tooth.parameters)}
    for names in sorted(set(tooth.points + tooth.wedge + helpers), key=lambda p: order[p[0]]):
        point(names)
    seed_points = [point(names) for names in tooth.points]
    seed = [sketch.sketchCurves.sketchLines.addByTwoPoints(a, b)
            for a, b in zip(seed_points, seed_points[1:])]
    for names in tooth.wedge:
        line = sketch.sketchCurves.sketchLines.addByTwoPoints(center, point(names))
        line.isConstruction = True
        line.attributes.add(ATTRIBUTE_GROUP, prefix, "sector-boundary")
    pitch_circle = sketch.sketchCurves.sketchCircles.addByCenterRadius(
        center, tooth.values[tooth.name("rp")])
    pitch_circle.isConstruction = True
    diameter = dimensions.addDiameterDimension(
        pitch_circle, adsk.core.Point3D.create(origin.x, origin.y + tooth.values[tooth.name("rp")], 0))
    diameter.parameter.expression = compiler.expression(tooth.name("pitch"))
    pitch_circle.attributes.add(ATTRIBUTE_GROUP, prefix, "pitch-circle")

    constraints = sketch.geometricConstraints
    pattern_input = constraints.createCircularPatternInput(seed, center)
    pattern_input.quantity = adsk.core.ValueInput.createByString(compiler.expression(tooth.name("teeth")))
    pattern_input.totalAngle = adsk.core.ValueInput.createByString("360 deg")
    pattern = constraints.addCircularPattern(pattern_input)
    if not pattern:
        raise RuntimeError("Fusion could not create the circular sketch pattern.")

    metadata = {
        "schema": 4, "kind": "spur-gear", "prefix": prefix, "name": prefix,
        "inputs": {key: tooth.name(key) for key in INPUT_KEYS},
        "backlashConvention": "pitch-circle-tooth-thinning-per-gear",
        "profile": "line-approximated-involute",
    }
    from .sketch_storage import attach_storage
    attach_storage(metadata,records,center)
    sketch.attributes.add(ATTRIBUTE_GROUP, prefix, json.dumps(metadata))
    center.attributes.add(ATTRIBUTE_GROUP, prefix, "center")
    seed[0].attributes.add(ATTRIBUTE_GROUP, prefix, "master-tooth")
    # Do not check sketch.profiles here: an edited sketch's profiles may not be
    # final until Fusion finishes the command / exits sketch edit mode.
    return prefix


@batched_sketch_compute
def compact_sketch_parameters(design, sketch):
    """Upgrade legacy gears in the active sketch without replacing their curves.

    Must run inside a command execute transaction. External references are
    rewritten too; any parameter Fusion cannot delete is retained, never forced.
    """
    results = []
    for attribute in list(sketch.attributes.itemsByGroup(ATTRIBUTE_GROUP)):
        metadata = json.loads(attribute.value)
        if metadata.get("schema") != 1:
            continue
        prefix = metadata["prefix"]
        inputs = metadata["inputs"]
        values = [design.userParameters.itemByName(inputs[key]).value for key in LEGACY_INPUT_KEYS]
        tooth = build_legacy_tooth_from_inputs(values, prefix=prefix)
        specifications = []
        for original in tooth.parameters:
            actual = design.userParameters.itemByName(original.name)
            if not actual:
                # New local calculations and the two new input fields did not
                # exist in schema 1. Preserve the old graph, not today's graph.
                continue
            # Preserve the actual expressions if a user has edited a calculation.
            specifications.append(Parameter(actual.name, actual.unit, actual.expression))
        compiler = InlineExpressions(specifications, inputs.values())
        legacy_names = {spec.name for spec in specifications} - set(inputs.values())
        dimensions = [dim.parameter for dim in sketch.sketchDimensions if dim.parameter]
        coordinates = {name for pair in tooth.points + tooth.wedge for name in pair}
        for parameter in dimensions:
            if parameter.expression.strip() in coordinates:
                compiler.bind(parameter.expression.strip(), parameter.name)
        if coordinates - compiler.references.keys():
            raise ValueError(f"Cannot upgrade {prefix}: its original coordinate dimensions have been edited.")

        center = None
        for point in sketch.sketchPoints:
            tag = point.attributes.itemByName(ATTRIBUTE_GROUP, prefix)
            if tag and tag.value == "center":
                center = point
                break
        if not center:
            raise ValueError(f"Cannot upgrade {prefix}: its center point could not be found.")

        for names in _helper_points(tooth):
            # Evaluate with Fusion to preserve edited expressions and unit rules.
            xy = [design.unitsManager.evaluateExpression(compiler.expression(name), "cm") for name in names]
            point = _coordinate_point(sketch, center, names, xy, compiler)
            point.attributes.add(ATTRIBUTE_GROUP, prefix, "inline-calculation")

        for parameter in list(design.allParameters):
            if parameter.name in legacy_names:
                continue
            original_expression = parameter.expression

            def replace(name):
                if name not in legacy_names:
                    return name
                expression = compiler.expression(
                    name, expand_self=compiler.references.get(name) == parameter.name)
                return "(" + expression + ")"

            inline = substitute_identifiers(original_expression, replace)
            if inline != original_expression:
                parameter.expression = inline

        remaining = set(legacy_names)
        while remaining:
            removed = set()
            for name in remaining:
                parameter = design.userParameters.itemByName(name)
                if not parameter or (parameter.isDeletable and parameter.deleteMe()):
                    removed.add(name)
            if not removed:
                break
            remaining -= removed
        metadata["schema"] = 2
        metadata["retainedCalculations"] = sorted(remaining)
        attribute.value = json.dumps(metadata)
        results.append((prefix, len(legacy_names) - len(remaining), sorted(remaining)))
    return results
