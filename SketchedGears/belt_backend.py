"""Native belt sketch: two arcs, two straight flanks and three radial guides."""
import json
import math

import adsk.core
import adsk.fusion

from .belt_arc_geometry import (build_arc_belt_from_inputs, ARC_BELT_INPUT_KEYS,
                                ARC_BELT_PROFILE)
from .fusion_backend import prepare_inputs, ATTRIBUTE_GROUP
from .naming import validate_gear_name
from .sketch_compute import batched_sketch_compute


@batched_sketch_compute
def create_belt(design, sketch, center, values, expressions, name, *, local_inputs=True):
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError('Enable Capture Design History before creating a belt.')
    if center.parentSketch != sketch or abs(center.geometry.z) > 1e-6:
        raise ValueError('Select a centre point in the active sketch plane.')
    constraints = sketch.geometricConstraints
    if not hasattr(constraints, 'createCircularPatternInput'):
        raise ValueError('This Fusion version does not support circular sketch patterns through the API.')
    prefix = validate_gear_name(name, (p.name for p in design.allParameters))
    shape = build_arc_belt_from_inputs(values, prefix)
    compiler, records = prepare_inputs(design, sketch, center, shape, expressions,
                                       ARC_BELT_INPUT_KEYS, local_inputs)
    origin = center.geometry
    dimensions = sketch.sketchDimensions
    lines, arcs = sketch.sketchCurves.sketchLines, sketch.sketchCurves.sketchArcs

    def at(x, y):
        return adsk.core.Point3D.create(origin.x+x, origin.y+y, 0)

    def position(pair):
        return at(*shape.xy(pair))

    def value(key):
        return shape.values[shape.name(key)]

    def expression(key):
        return compiler.expression(shape.name(key))

    def drive(dimension, source):
        if not dimension or not dimension.parameter:
            raise RuntimeError('Fusion could not create a belt driving dimension.')
        dimension.parameter.expression = source
        return dimension

    root = arcs.addByCenterStartSweep(center, position(shape.points[0]), value('root_angle'))
    tip = arcs.addByCenterStartSweep(center, position(shape.points[2]), value('tip_angle'))
    if not root or not tip:
        raise RuntimeError('Fusion could not create the belt arcs.')
    last = sketch.sketchPoints.add(position(shape.points[4]))
    flank_one = lines.addByTwoPoints(root.endSketchPoint, tip.startSketchPoint)
    flank_two = lines.addByTwoPoints(tip.endSketchPoint, last)
    if not flank_one or not flank_two:
        raise RuntimeError('Fusion could not create the straight belt flanks.')
    guides = [lines.addByTwoPoints(center, point)
              for point in (root.startSketchPoint, root.endSketchPoint, last)]
    for guide in guides:
        if not guide:
            raise RuntimeError('Fusion could not create a belt radial guide.')
        guide.isConstruction = True
        guide.attributes.add(ATTRIBUTE_GROUP, prefix, 'radial-guide')
    if not constraints.addVertical(guides[0]):
        raise RuntimeError('Fusion could not orient the belt sector.')
    if not constraints.addEqual(guides[0], guides[2]):
        raise RuntimeError('Fusion could not constrain the root radii equally.')
    drive(dimensions.addRadialDimension(root, at(-value('root_radius')*.2, value('root_radius'))),
          expression('root_radius'))
    drive(dimensions.addRadialDimension(tip, at(-value('tip_radius')*.3, value('tip_radius')*.9)),
          expression('tip_radius'))
    # Fusion chooses the angular quadrant from the text position.
    for i, pair in enumerate(((guides[0], guides[1]), (guides[1], guides[2]))):
        angle = math.pi/2+(i+.5)*value('root_angle')
        r = value('root_radius')*(.72-.15*i)
        drive(dimensions.addAngularDimension(*pair, at(r*math.cos(angle), r*math.sin(angle))),
              expression('root_angle'))
    # An angle alone admits both intersections with the tip circle. Control
    # the short flank length; the long-chord solution cannot satisfy this.
    b, c = shape.xy(shape.points[1]), shape.xy(shape.points[2])
    drive(dimensions.addDistanceDimension(root.endSketchPoint, tip.startSketchPoint,
          adsk.fusion.DimensionOrientations.AlignedDimensionOrientation,
          at((b[0]+c[0])/2-.2, (b[1]+c[1])/2)), expression('flank_length'))
    if not constraints.addEqual(flank_one, flank_two):
        raise RuntimeError('Fusion could not constrain the belt flanks equally.')

    seed = [root, flank_one, tip, flank_two]
    pattern = constraints.createCircularPatternInput(seed, center)
    pattern.quantity = adsk.core.ValueInput.createByString(expression('teeth'))
    pattern.totalAngle = adsk.core.ValueInput.createByString('360 deg')
    if not constraints.addCircularPattern(pattern):
        raise RuntimeError('Fusion could not create the belt tooth pattern.')
    for key, construction, tag in (('rp', True, 'pitch-circle'), ('outer_radius', False, 'outer-circle')):
        circle = sketch.sketchCurves.sketchCircles.addByCenterRadius(center, value(key))
        circle.isConstruction = construction
        drive(dimensions.addDiameterDimension(circle, at(value(key)*.4, value(key))),
              f'2*({expression(key)})')
        circle.attributes.add(ATTRIBUTE_GROUP, prefix, tag)

    metadata = dict(schema=10, kind='timing-belt', prefix=prefix, name=prefix,
                    inputs={key:shape.name(key) for key in ARC_BELT_INPUT_KEYS},
                    profile=ARC_BELT_PROFILE, pitchLine='backing-midline',
                    masterTokens=[curve.entityToken for curve in seed],
                    thicknessConvention='backing-excluding-teeth',
                    flankConvention='angle-from-inward-root-radius-near-intersection')
    from .sketch_storage import attach_storage
    attach_storage(metadata, records, center)
    sketch.attributes.add(ATTRIBUTE_GROUP, prefix, json.dumps(metadata))
    center.attributes.add(ATTRIBUTE_GROUP, prefix, 'center')
    for curve, tag in ((root, 'timing-belt-contour'),
                       (flank_one, 'timing-belt-master-tooth'),
                       (tip, 'timing-belt-contour'), (flank_two, 'timing-belt-contour')):
        curve.attributes.add(ATTRIBUTE_GROUP, prefix, tag)
    return prefix
