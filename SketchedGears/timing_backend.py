"""Native Timing Pulley sketch: half a tooth of named points, mirrored and patterned.

Same method as the cogwheel (fusion_backend._ToothBuilder): the left half of one
tooth pointing along +Y is dimensioned to the centre, the right half is
symmetric about a vertical construction centreline, and a circular pattern
repeats the tooth. Geometry: pulley_geometry.py.
"""
import json

import adsk.fusion

from .fusion_backend import (_ToothBuilder, LEFT, RIGHT, prepare_inputs, pitch_circle_and_pattern, pinned,
                             ATTRIBUTE_GROUP)
from .naming import validate_gear_name
from .pulley_geometry import build_pulley_from_inputs, PULLEY_INPUT_KEYS, PULLEY_PROFILE
from .sketch_compute import batched_sketch_compute


class _PulleyBuilder(_ToothBuilder):
    """Left half: G --floor arc--> B --flank line--> A --land arc--> K (on the centreline).

    Dimensions (no redundancy, no constraint with two nearby solutions):
    - A and B: horizontal + vertical to the centre.
    - G (floor arc end in the middle of the groove): horizontal only; the floor
      arc's radius follows from B.
    Right half: B' symmetric to B about the centreline; A' and G' lie on arcs
    around O, so each reuses the left horizontal dimension instead. One land arc
    spans A' to A over the top; the centreline's end K lies on it.
    """

    title = "Timing Pulley"

    def half(self, side, mirror=None):
        tooth = self.tooth
        flank = "left" if side == LEFT else "right"
        with self.named(flank + " flank line"):
            line = self.curves.sketchLines.addByTwoPoints(self.position("B", side), self.position("A", side))
            if not line:
                raise RuntimeError("Fusion could not create the flank line.")
        points = {"B": line.startSketchPoint, "A": line.endSketchPoint}
        self.locate(points["B"], "B", side, mirror)
        # A' gets no symmetry: the land arc centred on O would make it redundant.
        self.coordinates(points["A"], "A", side, vertical=mirror is None)
        # Groove floor arc between G (middle of the groove) and B, counter-clockwise.
        sweep = tooth.values[tooth.name("groove_angle")]-tooth.values[tooth.name("floor_angle")]
        floor = self.centered_arc(self.position("B" if side == LEFT else "G", side), sweep,
                                  flank + " groove floor arc")
        b_end = self.attach(floor, points["B"], flank + " groove floor arc to B")
        g_point = floor.endSketchPoint if b_end == floor.startSketchPoint else floor.startSketchPoint
        self.coordinates(g_point, "G", side, vertical=False)
        return {"floor": floor, "line": line, "points": points}

    def build(self):
        tooth = self.tooth
        left = self.half(LEFT)
        self.make_centreline(tooth.values[tooth.name("land_radius")])
        right = self.half(RIGHT, left)
        # One land arc from A' (right) counter-clockwise over the centreline to A.
        land = self.centered_arc(self.position("A", RIGHT), 2*tooth.values[tooth.name("land_angle")], "land arc")
        self.attach(land, right["points"]["A"], "land arc to right A")
        self.attach(land, left["points"]["A"], "land arc to left A")
        with self.named("centreline end K on land arc"):
            if not self.constraints.addCoincident(self.centreline.endSketchPoint, land):
                raise RuntimeError("Fusion could not put K on the land arc.")
        return [left["floor"], left["line"], land, right["line"], right["floor"]]


@batched_sketch_compute
def create_timing_wheel(design, sketch, center, values, expressions, name, *, local_inputs=True, probe=None):
    """Called only in a command execute transaction (Fusion rolls back failures)."""
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError('Enable Capture Design History before creating a timing pulley.')
    if center.parentSketch != sketch or abs(center.geometry.z) > 1e-6:
        raise ValueError('Select a centre point in the active sketch plane.')
    if not hasattr(sketch.geometricConstraints, 'createCircularPatternInput'):
        raise ValueError('This Fusion version does not support circular sketch patterns through the API.')
    prefix = validate_gear_name(name, (p.name for p in design.allParameters))
    shape = build_pulley_from_inputs(values, prefix)
    compiler, records = prepare_inputs(design, sketch, center, shape, expressions,
                                       PULLEY_INPUT_KEYS, local_inputs)
    builder = _PulleyBuilder(sketch, center, shape, compiler, probe)
    with pinned(center):
        seed = builder.build()
        pitch_circle_and_pattern(builder, seed, prefix)

    metadata = dict(schema=11, kind='timing-cogwheel', prefix=prefix, name=prefix,
                    inputs={key: shape.name(key) for key in PULLEY_INPUT_KEYS},
                    profile=PULLEY_PROFILE, pitchLine='source-belt-midline',
                    clearanceConvention='radial-and-pitch-line-per-side',
                    flankConvention='straight-belt-tooth-bent-around-pulley',
                    masterTokens=[curve.entityToken for curve in seed],
                    mirror='symmetry-about-construction-centreline')
    from .sketch_storage import attach_storage
    attach_storage(metadata, records, center)
    sketch.attributes.add(ATTRIBUTE_GROUP, prefix, json.dumps(metadata))
    center.attributes.add(ATTRIBUTE_GROUP, prefix, 'center')
    seed[0].attributes.add(ATTRIBUTE_GROUP, prefix, 'timing-cogwheel-master-tooth')
    for curve in seed[1:]:
        curve.attributes.add(ATTRIBUTE_GROUP, prefix, 'tooth-contour')
    builder.centreline.attributes.add(ATTRIBUTE_GROUP, prefix, 'tooth-centreline')
    return prefix
