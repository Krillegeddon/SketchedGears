"""Native internal (ring) gear sketch: the cogwheel's builder on an inward tooth.

The left half of one tooth along +Y is dimensioned to the centre, the right half
is symmetric about a vertical construction centreline, and a circular pattern
repeats the tooth (fusion_backend._ToothBuilder). A normal outer circle bounds the
ring. Geometry: internal_geometry.py.
"""
import json

import adsk.core
import adsk.fusion

from .fusion_backend import _ToothBuilder, prepare_inputs, pitch_circle_and_pattern, pinned, ATTRIBUTE_GROUP
from .geometry import BACKLASH_CONVENTION
from .internal_geometry import build_internal_gear_from_inputs, INTERNAL_INPUT_KEYS, INTERNAL_PROFILE
from .naming import validate_gear_name
from .sketch_compute import batched_sketch_compute


class _InternalToothBuilder(_ToothBuilder):
    title = "Internal Gear"
    # The chord RL lies at about -150 degrees: F's y cuts the bisector at ~60 degrees.
    fillet_centre_horizontal = False


@batched_sketch_compute
def create_internal_gear(design, sketch, center, values, expressions, name, *, local_inputs=True, probe=None):
    """Called only in a command execute transaction (Fusion rolls back failures)."""
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError('Enable Capture Design History before creating an internal gear.')
    if center.parentSketch != sketch or abs(center.geometry.z) > 1e-6:
        raise ValueError('Select a centre point in the active sketch plane.')
    if not hasattr(sketch.geometricConstraints, 'createCircularPatternInput'):
        raise ValueError('This Fusion version does not support circular sketch patterns through the API.')
    prefix = validate_gear_name(name, (p.name for p in design.allParameters))
    shape = build_internal_gear_from_inputs(values, prefix)
    compiler, records = prepare_inputs(design, sketch, center, shape, expressions,
                                       INTERNAL_INPUT_KEYS, local_inputs)
    builder = _InternalToothBuilder(sketch, center, shape, compiler, probe)
    with pinned(center):
        seed, info = builder.build()
        pitch_circle_and_pattern(builder, seed, prefix)

    builder.step('outer circle')
    origin = center.geometry
    radius = shape.values[shape.name('outer_radius')]
    outer = sketch.sketchCurves.sketchCircles.addByCenterRadius(center, radius)
    dimension = sketch.sketchDimensions.addDiameterDimension(
        outer, adsk.core.Point3D.create(origin.x+radius*.7, origin.y+radius*.7, 0))
    if not dimension or not dimension.parameter:
        raise RuntimeError('Fusion could not dimension the outer circle.')
    dimension.parameter.expression = f'2*({compiler.expression(shape.name("outer_radius"))})'
    outer.attributes.add(ATTRIBUTE_GROUP, prefix, 'outer-circle')

    metadata = dict(schema=12, kind='internal-gear', prefix=prefix, name=prefix,
                    inputs={key: shape.name(key) for key in INTERNAL_INPUT_KEYS},
                    profile=INTERNAL_PROFILE, backlashConvention=BACKLASH_CONVENTION,
                    thicknessConvention='radial-material-outside-root-circle',
                    tipHandle=info['tip_handle'], startHandle=info['start_handle'],
                    masterTokens=[curve.entityToken for curve in seed],
                    splineTokens=[spline.entityToken for spline in info['splines']],
                    mirror='symmetry-about-construction-centreline')
    from .sketch_storage import attach_storage
    attach_storage(metadata, records, center)
    sketch.attributes.add(ATTRIBUTE_GROUP, prefix, json.dumps(metadata))
    center.attributes.add(ATTRIBUTE_GROUP, prefix, 'center')
    seed[0].attributes.add(ATTRIBUTE_GROUP, prefix, 'internal-gear-master-tooth')
    for curve in seed[1:]:
        curve.attributes.add(ATTRIBUTE_GROUP, prefix, 'tooth-contour')
    info['centreline'].attributes.add(ATTRIBUTE_GROUP, prefix, 'tooth-centreline')
    return prefix
