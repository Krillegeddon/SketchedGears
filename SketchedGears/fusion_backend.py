"""Native, persistent Fusion sketch creation. Must run inside Fusion.

A cogwheel tooth is drawn as named points with horizontal/vertical dimensions to
the centre, joined per flank by a root arc, a fillet arc, a line and a fitted
spline, and across the tip by one arc. The right flank is drawn explicitly with
mirrored positions; its dimensions reuse the left flank's dimension parameters.
A CircularPatternConstraint repeats the tooth. See docs/spline-tooth-sketch.md.
"""

import json
import math
from contextlib import contextmanager

import adsk.core
import adsk.fusion

from .geometry import (build_tooth_from_inputs, InlineExpressions, INPUT_KEYS, FIT_POINTS,
                       HANDLE_ENDS, HANDLE_POINTS, PROFILE, BACKLASH_CONVENTION)
from .naming import next_gear_name, validate_gear_name
from .constraint_graph import optional_items


from .identity import ATTRIBUTE_GROUP
from .sketch_compute import batched_sketch_compute, pinned


LEFT, RIGHT = -1, 1


class ProbeStop(Exception):
    """Raised by a step probe to stop building after a given number of steps."""


class StepProbe:
    """Diagnostics: record step labels and optionally stop after `limit` steps."""

    def __init__(self, limit=None):
        self.limit = limit
        self.trace = []
        self.builder = None  # set by the builder, to inspect its entities after a stop
        self.dimensions = []  # every driven dimension: computed vs Fusion's evaluated value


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
def create_gear(design, sketch, center, values, expressions, name=None, *, local_inputs=True, probe=None):
    """Called only in a command execute transaction (Fusion rolls back failures).

    `probe` (a StepProbe) is for diagnostics only (cogwheel_diagnostics).
    """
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
    compiler, records = prepare_inputs(design, sketch, center, tooth, expressions, local_inputs=local_inputs)
    builder = _ToothBuilder(sketch, center, tooth, compiler, probe)
    with pinned(center):
        seed, info = builder.build()
        pitch_circle_and_pattern(builder, seed, prefix)

    metadata = {
        "schema": 4, "kind": "spur-gear", "prefix": prefix, "name": prefix,
        "inputs": {key: tooth.name(key) for key in INPUT_KEYS},
        "backlashConvention": BACKLASH_CONVENTION,
        "profile": PROFILE,
        "tipHandle": info["tip_handle"],
        "startHandle": info["start_handle"],
        "masterTokens": [curve.entityToken for curve in seed],
        "splineTokens": [spline.entityToken for spline in info["splines"]],
        "mirror": "symmetry-about-construction-centreline",
    }
    from .sketch_storage import attach_storage
    attach_storage(metadata, records, center)
    sketch.attributes.add(ATTRIBUTE_GROUP, prefix, json.dumps(metadata))
    center.attributes.add(ATTRIBUTE_GROUP, prefix, "center")
    seed[0].attributes.add(ATTRIBUTE_GROUP, prefix, "master-tooth")
    for curve in seed[1:]:
        curve.attributes.add(ATTRIBUTE_GROUP, prefix, "tooth-contour")
    info["centreline"].attributes.add(ATTRIBUTE_GROUP, prefix, "tooth-centreline")
    # Do not check sketch.profiles here: an edited sketch's profiles may not be
    # final until Fusion finishes the command / exits sketch edit mode.
    return prefix


def pitch_circle_and_pattern(builder, seed, prefix):
    """Construction pitch circle (diameter dimension) and the circular tooth pattern."""
    sketch, center, shape, compiler = builder.sketch, builder.center, builder.tooth, builder.compiler
    builder.step("pitch circle")
    origin = center.geometry
    rp = shape.values[shape.name("rp")]
    pitch_circle = sketch.sketchCurves.sketchCircles.addByCenterRadius(center, rp)
    pitch_circle.isConstruction = True
    diameter = sketch.sketchDimensions.addDiameterDimension(
        pitch_circle, adsk.core.Point3D.create(origin.x+rp*.7, origin.y-rp*.7, 0))
    diameter.parameter.expression = compiler.expression(shape.name("pitch"))
    pitch_circle.attributes.add(ATTRIBUTE_GROUP, prefix, "pitch-circle")

    constraints = sketch.geometricConstraints
    builder.step("circular pattern")
    pattern_input = constraints.createCircularPatternInput(seed, center)
    pattern_input.quantity = adsk.core.ValueInput.createByString(compiler.expression(shape.name("teeth")))
    pattern_input.totalAngle = adsk.core.ValueInput.createByString("360 deg")
    if not constraints.addCircularPattern(pattern_input):
        raise RuntimeError("Fusion could not create the circular sketch pattern.")


class _ToothBuilder:
    """Draws one master tooth: the left half dimensioned, the right half mirrored.

    Every point is fixed by values, never by a constraint with two solutions
    (radius + chord, parallel + length, Equal): those flipped when the user
    changed module or tooth count in 0.16.4.
    Left half (no redundant constraints):
    - S, the fit points, Q and both fillet arc ends R and L: horizontal + vertical
      to the centre.
    - F (fillet centre): one coordinate; it lies on the perpendicular bisector
      of RL, which that coordinate cuts once.
    - X (root arc end): horizontal only; the arc's radius follows from R.
    - Tangent handles at S and Q: their free end gets horizontal + vertical dimensions.
    Right half, like Fusion's Mirror: symmetry constraints about a vertical
    construction centreline O-K for R, L, S, the fit points and both handle ends.
    F', X' and Q' get the left flank's single dimension instead (a symmetry
    constraint would be redundant there). K lies on the tip arc.
    Tangency follows from the coordinates; no tangent constraints.
    """

    title = "Cogwheel"  # prefix of error messages
    # Which coordinate of F is dimensioned (True: x). The chord RL lies at about
    # 125-145 degrees for every cogwheel, so x cuts the bisector at 38 degrees or
    # more. Fixed per tooth type: an edited gear keeps the same dimensions.
    fillet_centre_horizontal = True

    def __init__(self, sketch, center, tooth, compiler, probe=None):
        self.probe = probe
        self.flanks = {}  # LEFT/RIGHT -> flank() result, for diagnostics
        if probe is not None:
            probe.builder = self
        self.sketch = sketch
        self.center = center
        self.tooth = tooth
        self.compiler = compiler
        self.origin = center.geometry
        self.curves = sketch.sketchCurves
        self.constraints = sketch.geometricConstraints
        self.dimensions = sketch.sketchDimensions
        orientations = adsk.fusion.DimensionOrientations
        self.horizontal = orientations.HorizontalDimensionOrientation
        self.vertical = orientations.VerticalDimensionOrientation

    def step(self, label):
        """Name the next operation; a probe may stop the build here."""
        self.label = label
        if self.probe is not None:
            if self.probe.limit is not None and len(self.probe.trace) >= self.probe.limit:
                raise ProbeStop(label)
            self.probe.trace.append(label)

    @contextmanager
    def named(self, label):
        self.step(label)
        try:
            yield
        except ProbeStop:
            raise
        except Exception as error:
            if str(error).startswith(self.title + " — "):
                raise
            raise RuntimeError(f"{self.title} — {label}: {error}") from error

    def at(self, x, y):
        return adsk.core.Point3D.create(self.origin.x+x, self.origin.y+y, 0)

    def position(self, key, side):
        return self.at(*self.tooth.position(key, side))

    def drive(self, dimension, name, label):
        if not dimension or not dimension.parameter:
            raise RuntimeError("Fusion could not create the " + label + " dimension.")
        value = self.tooth.values[name]
        expression = self.compiler.expression(name)
        # Unsigned dimensions: a (rare) negative magnitude means the point lies
        # across the centreline; its distance is still positive.
        dimension.parameter.expression = expression if value >= 0 else f"abs({expression})"
        if value >= 0 and name not in self.compiler.references:
            self.compiler.bind(name, dimension.parameter.name)
        if self.probe is not None:
            self.probe.dimensions.append({
                "step": self.label, "name": name, "computed_cm": abs(value),
                "fusion_cm": getattr(dimension.parameter, "value", None),
                "expression": dimension.parameter.expression})
        return dimension

    def coordinates(self, point, key, side, horizontal=True, vertical=True):
        names = self.tooth.left[key]
        flank = "left" if side == LEFT else "right"
        for name, orientation, wanted, axis in ((names[0], self.horizontal, horizontal, "x"),
                                                (names[1], self.vertical, vertical, "y")):
            if wanted:
                with self.named(f"{flank} {key} {axis} dimension"):
                    dimension = self.dimensions.addDistanceDimension(
                        self.center, point, orientation, point.geometry)
                    self.drive(dimension, name, key + " coordinate")

    def joined(self, one, two):
        """True if the two points are one entity or already directly coincident."""
        if one == two:
            return True
        for point, other in ((one, two), (two, one)):
            for constraint in optional_items(point.geometricConstraints):
                coincident = adsk.fusion.CoincidentConstraint.cast(constraint)
                if coincident and ((coincident.point == point and coincident.entity == other)
                                   or (coincident.point == other and coincident.entity == point)):
                    return True
        return False

    def attach(self, curve, point, label):
        """Join the curve end nearest to `point` with it: exactly one coincident."""
        ends = (curve.startSketchPoint, curve.endSketchPoint)
        nearest = min(ends, key=lambda end: end.geometry.distanceTo(point.geometry))
        if not self.joined(nearest, point):
            with self.named(label):
                if not self.constraints.addCoincident(nearest, point):
                    raise RuntimeError("Fusion could not join the tooth contour.")
        return nearest

    def centered_arc(self, start, sweep, label):
        """Arc around the centre, created from coordinates only.

        Never pass the selected point itself: for the fixed sketch origin Fusion
        makes its own centre point plus an implicit coincident, and a second
        coincident over-constrains the sketch (seen in 0.16.0). The centre and
        both ends are joined explicitly afterwards, one coincident each.
        """
        with self.named(label):
            arc = self.curves.sketchArcs.addByCenterStartSweep(self.at(0, 0), start, sweep)
            if not arc:
                raise RuntimeError("Fusion could not create the arc.")
        if not self.joined(arc.centerSketchPoint, self.center):
            with self.named(label + " centre"):
                if not self.constraints.addCoincident(arc.centerSketchPoint, self.center):
                    raise RuntimeError("Fusion could not centre the arc.")
        return arc

    def flank(self, side, mirror=None, handles=True):
        """Root arc, fillet arc, line and spline of one flank, plus its handles.

        The left flank is dimensioned. For the right flank `mirror` is the left
        flank's result and the centreline exists: symmetry replaces dimensions.
        """
        tooth = self.tooth
        flank = "left" if side == LEFT else "right"
        keys = ("S", *FIT_POINTS, "Q")
        with self.named(flank + " spline"):
            fit = adsk.core.ObjectCollection.create()
            for key in keys:
                fit.add(self.position(key, side))
            spline = self.curves.sketchFittedSplines.add(fit)
            if not spline or spline.fitPoints.count != len(keys):
                raise RuntimeError("Fusion could not create the flank spline.")
        fits = {key: spline.fitPoints.item(i) for i, key in enumerate(keys)}
        start, end = spline.startSketchPoint, spline.endSketchPoint
        for key in keys[:-1]:
            self.locate(fits[key], key, side, mirror)
        # Q' gets no symmetry: the tip arc centred on O would make it redundant.
        self.coordinates(end, "Q", side, vertical=mirror is None)

        # Fillet arc around F, from coordinates, counter-clockwise over the short way.
        f, r, l = (tooth.position(k, side) for k in ("F", "R", "L"))
        direction = lambda p: math.atan2(p[1]-f[1], p[0]-f[0])
        sweep = math.remainder(direction(l)-direction(r), 2*math.pi)
        first = "R" if sweep > 0 else "L"
        with self.named(flank + " fillet arc"):
            fillet = self.curves.sketchArcs.addByCenterStartSweep(
                self.at(*f), self.position(first, side), abs(sweep))
            if not fillet:
                raise RuntimeError("Fusion could not create the root fillet arc.")
        ends = (fillet.startSketchPoint, fillet.endSketchPoint)
        points = {"F": fillet.centerSketchPoint,
                  "R": ends[0] if first == "R" else ends[1],
                  "L": ends[1] if first == "R" else ends[0]}
        # R and L are fixed; |FR| = |FL| puts F on the perpendicular bisector of
        # RL, and one coordinate of F cuts that line once: a unique solution.
        # (0.16.5-0.18.2 fixed F and R and gave L one coordinate, which left L
        # two solutions only about 2f apart: after a large parameter change
        # Fusion could land on the wrong one and draw the fillet the long way.)
        self.locate(points["R"], "R", side, mirror)
        self.locate(points["L"], "L", side, mirror)
        horizontal = self.fillet_centre_horizontal
        self.coordinates(points["F"], "F", side, horizontal=horizontal, vertical=not horizontal)
        with self.named(flank + " line LS"):
            line = self.curves.sketchLines.addByTwoPoints(points["L"], start)
            if not line:
                raise RuntimeError("Fusion could not create the flank line.")

        # Root arc between X (middle of the tooth space) and R, counter-clockwise.
        sweep = math.atan2(*tooth.xy(tooth.left["X"])) - math.atan2(*tooth.xy(tooth.left["R"]))
        root = self.centered_arc(self.position("R" if side == LEFT else "X", side), sweep,
                                 flank + " root arc")
        r_end = self.attach(root, points["R"], flank + " root arc to R")
        x_point = root.endSketchPoint if r_end == root.startSketchPoint else root.startSketchPoint
        self.coordinates(x_point, "X", side, vertical=False)

        result = {"root": root, "fillet": fillet, "line": line, "spline": spline,
                  "points": {**points, **fits}, "side": side, "mirror": mirror}
        if handles:
            self.add_handles(result)
        return result

    def add_handles(self, flank):
        """Tangent handles at S and Q of a flank (see flank())."""
        spline, points = flank["spline"], flank["points"]
        flank["handles"] = {key: self.handle(spline, points[key], key, flank["side"], flank["mirror"])
                            for key in HANDLE_POINTS}
        flank["mode"] = flank["handles"]["Q"][0]

    def locate(self, point, key, side, mirror):
        """Left: coordinate dimensions. Right: symmetric to the left point."""
        if mirror is None:
            self.coordinates(point, key, side)
            return
        with self.named(f"right {key} symmetric to left"):
            if not self.constraints.addSymmetry(mirror["points"][key], point, self.centreline):
                raise RuntimeError("Fusion could not add the symmetry constraint.")

    def handle(self, spline, fit, key, side, mirror):
        """Dimension (or mirror) the free end of the tangent handle at fit point `key`."""
        tooth = self.tooth
        flank = "left" if side == LEFT else "right"
        with self.named(f"{flank} handle at {key}"):
            handle = spline.activateTangentHandle(fit)
            if not handle or handle.length <= 0:
                raise RuntimeError("Fusion could not activate the spline handle.")
        q = fit.geometry
        ends = (handle.startSketchPoint, handle.endSketchPoint)
        distances = [p.geometry.distanceTo(q) for p in ends]
        span = handle.length
        dx, dy = tooth.handle_direction[key]
        outward = (side*tooth.values[dx], tooth.values[dy])
        along = [(p.geometry.x-q.x)*outward[0]+(p.geometry.y-q.y)*outward[1] for p in ends]
        if abs(distances[0]-distances[1]) < .25*span:
            # Handle centred on its fit point: dimension one end at half the length.
            direction, scale, mode = HANDLE_POINTS[key], .5, "centred"
            outer = 0 if along[0] > along[1] else 1
            index = outer if direction == "out" else 1-outer
        else:
            index = 0 if distances[0] > distances[1] else 1
            direction = "out" if along[index] > 0 else "in"
            scale, mode = 1.0, "one-sided"
        name = key + HANDLE_ENDS[(direction, scale)]
        if mirror is None:
            self.coordinates(ends[index], name, side)
        elif mirror["handles"][key][0] != mode:
            raise RuntimeError(f"{self.title} — right handle at {key}: Fusion drew the two handles differently.")
        else:
            with self.named(f"right handle at {key} symmetric to left"):
                if not self.constraints.addSymmetry(mirror["handles"][key][1], ends[index], self.centreline):
                    raise RuntimeError("Fusion could not add the symmetry constraint.")
        return mode, ends[index]

    def make_centreline(self, length):
        """Vertical construction line O-K, the mirror line of the master tooth."""
        with self.named("centreline"):
            self.centreline = self.curves.sketchLines.addByTwoPoints(self.center, self.at(0, length))
            if not self.centreline:
                raise RuntimeError("Fusion could not create the tooth centreline.")
            self.centreline.isConstruction = True
        with self.named("centreline vertical"):
            if not self.constraints.addVertical(self.centreline):
                raise RuntimeError("Fusion could not make the centreline vertical.")

    def build(self):
        tooth = self.tooth
        left = self.flanks[LEFT] = self.flank(LEFT)
        self.make_centreline(tooth.values[tooth.name("ra")])
        # The right handles come last: the symmetry of a handle end pulls on its
        # fit point, and Q' is only fully determined once the tip arc closes.
        right = self.flanks[RIGHT] = self.flank(RIGHT, left, handles=False)
        tip_angle = tooth.values[tooth.name("Q_a")]
        # One tip arc from Q' (right) counter-clockwise over the centreline to Q.
        tip = self.tip = self.centered_arc(self.position("Q", RIGHT), 2*tip_angle, "tip arc")
        self.attach(tip, right["spline"].endSketchPoint, "tip arc to right Q")
        self.attach(tip, left["spline"].endSketchPoint, "tip arc to left Q")
        with self.named("centreline end K on tip arc"):
            if not self.constraints.addCoincident(self.centreline.endSketchPoint, tip):
                raise RuntimeError("Fusion could not put K on the tip arc.")
        self.add_handles(right)
        seed = [left["root"], left["fillet"], left["line"], left["spline"], tip,
                right["spline"], right["line"], right["fillet"], right["root"]]
        return seed, {"tip_handle": left["mode"], "start_handle": left["handles"]["S"][0], "splines": [left["spline"], right["spline"]],
                      "centreline": self.centreline}
