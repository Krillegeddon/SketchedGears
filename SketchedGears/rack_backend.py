"""Native persistent rack, tied to a selected pitch line and two sketch points."""

from .sketch_compute import batched_sketch_compute

import json
import math
from contextlib import contextmanager

import adsk.core
import adsk.fusion

from .naming import validate_gear_name
from .fusion_backend import ATTRIBUTE_GROUP, prepare_inputs
from .rack_geometry import rack_frame, build_rack_from_inputs,RACK_INPUT_KEYS
from .constraint_graph import connected,apply_coincidence,optional_items


@contextmanager
def _operation(label):
    try:
        yield
    except Exception as error:
        if str(error).startswith("Rack — "):
            raise
        raise RuntimeError(f"Rack — {label}: {error}") from error


def read_references(sketch,pitch_line,start,back):
    if any(entity.parentSketch != sketch for entity in (pitch_line,start,back)):
        raise ValueError("All three references must belong to the active sketch.")
    points = (pitch_line.startSketchPoint.geometry,pitch_line.endSketchPoint.geometry,start.geometry,back.geometry)
    if any(abs(point.z) > 1e-6 for point in points):
        raise ValueError("All rack references must lie on the sketch plane.")
    return rack_frame(*[(point.x,point.y) for point in points])


def _constrain_start(constraints,start,pitch_line):
    def neighbors(entity):
        point = adsk.fusion.SketchPoint.cast(entity)
        if not point:
            return []
        if point in (pitch_line.startSketchPoint,pitch_line.endSketchPoint):
            return [pitch_line]
        if any(curve == pitch_line for curve in optional_items(point.connectedEntities)):
            return [pitch_line]
        result = []
        for constraint in optional_items(point.geometricConstraints):
            coincident = adsk.fusion.CoincidentConstraint.cast(constraint)
            if coincident:
                result.append(coincident.entity if coincident.point == point else coincident.point)
            midpoint = adsk.fusion.MidPointConstraint.cast(constraint)
            if midpoint and midpoint.point == point:
                result.append(midpoint.midPointCurve)
        return result
    if connected(start,pitch_line,neighbors):
        return
    if not (start.isFixed and pitch_line.isFixed):
        def still_on_line():
            a,b,p = pitch_line.startSketchPoint.geometry,pitch_line.endSketchPoint.geometry,start.geometry
            length = math.hypot(b.x-a.x,b.y-a.y)
            if length <= 1e-6 or abs(p.z)>1e-6:
                return False
            return abs((p.x-a.x)*(b.y-a.y)-(p.y-a.y)*(b.x-a.x))/length <= 1e-6
        apply_coincidence(lambda:constraints.addCoincident(start,pitch_line),still_on_line)


def _perpendicular(constraints,line,reference):
    for existing in optional_items(line.geometricConstraints):
        relation = adsk.fusion.PerpendicularConstraint.cast(existing)
        if relation and ((relation.lineOne == line and relation.lineTwo == reference)
                         or (relation.lineTwo == line and relation.lineOne == reference)):
            return
    constraints.addPerpendicular(line,reference)


@batched_sketch_compute
def create_rack(design,sketch,pitch_line,start,back,values,expressions,name,*,local_inputs=True):
    """Run in an execute transaction; no source line's construction flag changes."""
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError("Enable Capture Design History before creating a rack.")
    if not hasattr(sketch.geometricConstraints,"createRectangularPatternInput"):
        raise ValueError("This Fusion version does not support rectangular sketch patterns through the API.")
    prefix = validate_gear_name(name,(p.name for p in design.allParameters))
    frame = read_references(sketch,pitch_line,start,back)
    rack = build_rack_from_inputs(values,frame.back_height,prefix)
    compiler,records = prepare_inputs(design,sketch,start,rack,expressions,RACK_INPUT_KEYS,local_inputs)
    constraints = sketch.geometricConstraints
    dimensions = sketch.sketchDimensions
    lines = sketch.sketchCurves.sketchLines
    aligned = adsk.fusion.DimensionOrientations.AlignedDimensionOrientation

    def position(local):
        x,y = frame.world(local)
        return adsk.core.Point3D.create(x,y,0)

    def measure(a,b,expression=None,label="aligned distance"):
        with _operation("adding dimension "+label):
            dimension = dimensions.addDistanceDimension(a,b,aligned,b.geometry,True)
        if not dimension or not dimension.parameter:
            raise RuntimeError("Fusion could not create a rack coordinate dimension.")
        if expression is not None:
            with _operation("setting expression for "+label):
                dimension.parameter.expression = expression
        return dimension.parameter.name

    def helper(a,b):
        # Allocate our own endpoint explicitly, rather than asking line creation
        # to infer a point from coincident coordinates in the user's geometry.
        endpoint = adsk.fusion.SketchPoint.cast(b)
        if not endpoint:
            endpoint = sketch.sketchPoints.add(b)
        line = lines.addByTwoPoints(a,endpoint)
        line.isConstruction = True
        return line

    with _operation("connecting Start Point to Pitch Line"):
        _constrain_start(constraints,start,pitch_line)
    with _operation("creating the travel guide"):
        guide = helper(start,position((rack.values[rack.name("linear_pitch")],0)))
        _constrain_start(constraints,guide.endSketchPoint,pitch_line)
        measure(start,guide.endSketchPoint,compiler.expression(rack.name("linear_pitch")))
    # Define the back geometrically instead of reading a driven height and
    # feeding it back into dimensions in the same sketch solver transaction.
    with _operation("creating the back reference rail"):
        foot = sketch.sketchPoints.add(position((frame.back_projection,0)))
        projection = helper(foot,back)
        _perpendicular(constraints,projection,guide)
        _constrain_start(constraints,foot,pitch_line)
        back_rail = helper(back,position((frame.back_projection+rack.values[rack.name("linear_pitch")],-frame.back_height)))
        _perpendicular(constraints,back_rail,projection)
        measure(back,back_rail.endSketchPoint,compiler.expression(rack.name("linear_pitch")),"back rail length")

    zero = {spec.name for spec in rack.parameters if spec.expression == "0 cm"}
    points = {rack.anchor:start}
    for name in rack.anchor:
        compiler.bind(name,"0 cm")
    stations = {}
    back_corners = set(rack.back_points[:2])

    def alias(name):
        while compiler.definitions[name] in compiler.definitions:
            name = compiler.definitions[name]
        return name

    def point(names):
        if names in points:
            return points[names]
        x,y = rack.xy(names)
        if names[0] in zero:
            station = start
            compiler.bind(names[0],"0 cm")
        elif alias(names[0]) in stations:
            station = stations[alias(names[0])]
        else:
            along = helper(start,position((x,0)))
            _constrain_start(constraints,along.endSketchPoint,pitch_line)
            sign = 1 if x > 0 else -1
            model = measure(start,along.endSketchPoint,f"abs({compiler.expression(names[0])})",names[0])
            compiler.bind(names[0],f"({sign}*{model})")
            station = along.endSketchPoint
            stations[alias(names[0])] = station
        if names[1] in zero:
            result = station
            compiler.bind(names[1],"0 cm")
        else:
            normal = helper(station,position((x,y)))
            with _operation("orienting normal for "+names[1]):
                _perpendicular(constraints,normal,guide)
            if names in back_corners:
                with _operation("connecting back corner "+names[1]+" to Back Point rail"):
                    _constrain_start(constraints,normal.endSketchPoint,back_rail)
            else:
                sign = 1 if y > 0 else -1
                model = measure(station,normal.endSketchPoint,f"abs({compiler.expression(names[1])})",names[1])
                compiler.bind(names[1],f"({sign}*{model})")
            result = normal.endSketchPoint
        points[names] = result
        return result

    order = {spec.name:i for i,spec in enumerate(rack.parameters)}
    for pair in sorted(set(rack.points+rack.helper_points+rack.back_points),key=lambda p:order[p[0]]):
        with _operation("placing coordinate "+pair[0]):
            point(pair)
    seed_points = [point(pair) for pair in rack.points]
    seed = [lines.addByTwoPoints(a,b) for a,b in zip(seed_points,seed_points[1:])]
    pattern_input = constraints.createRectangularPatternInput(
        seed,adsk.fusion.PatternDistanceType.SpacingPatternDistanceType)
    pattern_input.directionOneEntity = guide
    pattern_input.quantityOne = adsk.core.ValueInput.createByString(compiler.expression(rack.name("teeth")))
    pattern_input.distanceOne = adsk.core.ValueInput.createByString(compiler.expression(rack.name("linear_pitch")))
    pattern_input.quantityTwo = adsk.core.ValueInput.createByString("1")
    with _operation("creating the rectangular tooth pattern"):
        if not constraints.addRectangularPattern(pattern_input):
            raise RuntimeError("Fusion could not create the rack's rectangular sketch pattern.")
    closure = [seed_points[0]] + [point(pair) for pair in rack.back_points]
    for a,b in zip(closure,closure[1:]):
        lines.addByTwoPoints(a,b)
    metadata = {"schema":5,"kind":"rack","prefix":prefix,"name":prefix,"rootProfile":"sharp",
                "inputs":{key:rack.name(key) for key in RACK_INPUT_KEYS},
                "backReference":"construction-rail-through-back-point","backlashConvention":"pitch-line-tooth-thinning-per-rack",
                "startConvention":"first-rising-flank-pitch-crossing",
                "directionAtCreation":{"travel":frame.travel,"toothSide":frame.tooth_side}}
    from .sketch_storage import attach_storage
    attach_storage(metadata,records,start,{"pitch_line":pitch_line,"start":start,"back":back})
    sketch.attributes.add(ATTRIBUTE_GROUP,prefix,json.dumps(metadata))
    pitch_line.attributes.add(ATTRIBUTE_GROUP,prefix,"rack-pitch-line")
    start.attributes.add(ATTRIBUTE_GROUP,prefix,"rack-start")
    back.attributes.add(ATTRIBUTE_GROUP,prefix,"rack-back-point")
    seed[0].attributes.add(ATTRIBUTE_GROUP,prefix,"rack-master-tooth")
    return prefix
