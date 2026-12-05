"""Native radial sketch backend for timing belts, timing pulleys and internal gears."""
from .sketch_compute import batched_sketch_compute

import json

import adsk.core
import adsk.fusion

from .fusion_backend import prepare_inputs,ATTRIBUTE_GROUP
from .naming import validate_gear_name


@batched_sketch_compute
def create_ring(design,sketch,center,values,expressions,name,*,builder,input_keys,kind,profile,local_inputs=True,outer_circle=True):
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError('Enable Capture Design History before creating an annular sketch.')
    if center.parentSketch != sketch or abs(center.geometry.z) > 1e-6:
        raise ValueError('Select a center point in the active sketch plane.')
    if not hasattr(sketch.geometricConstraints,'createCircularPatternInput'):
        raise ValueError('This Fusion version does not support circular sketch patterns through the API.')
    prefix = validate_gear_name(name,(p.name for p in design.allParameters))
    shape = builder(values,prefix)
    compiler,records = prepare_inputs(design,sketch,center,shape,expressions,input_keys,local_inputs)
    origin = center.geometry
    dimensions = sketch.sketchDimensions
    points = {}

    def point(pair):
        if pair in points:
            return points[pair]
        xy = shape.xy(pair)
        # Calculation helpers use absolute offsets; their signed values remain
        # in expressions. The visible tooth sector itself is entirely positive.
        position = adsk.core.Point3D.create(origin.x+abs(xy[0]),origin.y+abs(xy[1]),0)
        result = sketch.sketchPoints.add(position)
        orientations = adsk.fusion.DimensionOrientations
        for key,value,orientation in zip(pair,xy,(orientations.HorizontalDimensionOrientation,
                                                  orientations.VerticalDimensionOrientation)):
            dim = dimensions.addDistanceDimension(center,result,orientation,position)
            if not dim or not dim.parameter:
                raise RuntimeError('Fusion could not create an annular-profile coordinate dimension.')
            dim.parameter.expression = f'abs({compiler.expression(key)})'
            compiler.bind(key,f'({1 if value > 0 else -1}*{dim.parameter.name})')
        points[pair] = result
        return result

    # Follow expression dependencies, reusing earlier coordinate dimensions.
    # Internal involute flanks precede their fillet centre. Timing profiles use
    # their direct radial graph. Both retain short persisted expressions.
    order = {spec.name:i for i,spec in enumerate(shape.parameters)}
    for pair in sorted(set(shape.helper_points+shape.points),key=lambda p:order[p[0]]):
        point(pair)
    seed_points = [point(pair) for pair in shape.points]
    seed = [sketch.sketchCurves.sketchLines.addByTwoPoints(a,b)
            for a,b in zip(seed_points,seed_points[1:])]
    constraints = sketch.geometricConstraints
    pattern = constraints.createCircularPatternInput(seed,center)
    pattern.quantity = adsk.core.ValueInput.createByString(compiler.expression(shape.name('teeth')))
    pattern.totalAngle = adsk.core.ValueInput.createByString('360 deg')
    if not constraints.addCircularPattern(pattern):
        raise RuntimeError('Fusion could not create the circular tooth pattern.')

    circles = [('rp',True,'pitch-circle')]
    if outer_circle:
        circles.append(('outer_radius',False,'outer-circle'))
    for key,construction,tag in circles:
        radius = shape.values[shape.name(key)]
        circle = sketch.sketchCurves.sketchCircles.addByCenterRadius(center,radius)
        circle.isConstruction = construction
        dim = dimensions.addDiameterDimension(circle,
            adsk.core.Point3D.create(origin.x,origin.y+radius,0))
        if not dim or not dim.parameter:
            raise RuntimeError('Fusion could not create an annular-profile circle dimension.')
        dim.parameter.expression = f'2*({compiler.expression(shape.name(key))})'
        circle.attributes.add(ATTRIBUTE_GROUP,prefix,tag)
    metadata = {'schema':7 if kind == 'internal-gear' else 9,'kind':kind,'prefix':prefix,'name':prefix,
                'inputs':{key:shape.name(key) for key in input_keys},'profile':profile}
    if kind == 'internal-gear':
        metadata.update(backlashConvention='pitch-circle-tooth-thinning-per-internal-gear',
                        thicknessConvention='radial-material-outside-root-circle')
    elif kind == 'timing-belt':
        metadata.update(pitchLine='backing-midline',thicknessConvention='backing-excluding-teeth')
    elif kind == 'timing-cogwheel':
        metadata.update(clearanceConvention='radial-and-pitch-line-per-side',pitchLine='source-belt-midline')
    from .sketch_storage import attach_storage
    attach_storage(metadata,records,center)
    sketch.attributes.add(ATTRIBUTE_GROUP,prefix,json.dumps(metadata))
    center.attributes.add(ATTRIBUTE_GROUP,prefix,'center')
    seed[0].attributes.add(ATTRIBUTE_GROUP,prefix,kind+'-master-tooth')
    return prefix
