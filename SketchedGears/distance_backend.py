"""Drive a chosen line by an exact open-belt centre distance, without callbacks."""
from .sketch_compute import batched_sketch_compute

import json
import uuid
from contextlib import contextmanager

import adsk.core
import adsk.fusion

from .distance_geometry import initial_expression,step_expression,guarded_expression,NEWTON_STEPS,DISTANCE_INPUT_KEYS,distance_from_inputs,distance_input_shape
from .local_parameters import InputCodec
from .sketch_storage import create_sketch_inputs,parameter_for,resolve

DISTANCE_GROUP='SketchedGearsTimingDistance'
_SOLVER_CODEC=InputCodec('cm',.05,.01)


@contextmanager
def _stage(description):
    try:
        yield
    except ValueError as error:
        raise ValueError('Timing Distance Line — '+description+': '+str(error)) from error
    except Exception as error:
        raise RuntimeError('Timing Distance Line — '+description+': '+str(error)) from error


def line_definition(sketch,line):
    tag=line.attributes.itemByName(DISTANCE_GROUP,'definition')
    if not tag:return None
    attribute=sketch.attributes.itemByName(DISTANCE_GROUP,tag.value)
    if not attribute:raise ValueError('The Timing Distance Line metadata is missing.')
    return json.loads(attribute.value)


from .line_dimension import check_line, _length_dimension


@batched_sketch_compute
def create_distance_line(design,sketch,line,input_values,expressions):
    """Execute transaction only: API errors roll back helper geometry and edits."""
    if design.designType!=adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError('Enable Capture Design History first.')
    check_line(sketch,line)
    result=distance_from_inputs(input_values)
    saved=line_definition(sketch,line)
    with _stage('creating or resolving the line length dimension'):
        dimension=resolve(design,sketch,saved['dimensionToken']) if saved else _length_dimension(sketch,line)
    if not dimension or not dimension.parameter:
        raise RuntimeError('Fusion could not drive this line. Check its existing dimensions and constraints.')
    output_dimension=dimension
    identifier=saved['id'] if saved else uuid.uuid4().hex
    prefix='TimingDistance'+identifier
    params,values=[],[]
    if saved:
        records=saved['inputRecords']
        refs={}
        for key in DISTANCE_INPUT_KEYS:
            record=records[key]
            label = 'Pitch' if key == 'module' else key.replace('_', ' ').title()
            with _stage('resolving '+label+' input dimension'):
                parameter=parameter_for(design,sketch,record)
            codec=InputCodec(record['unit'],record['offset'],record['scale'])
            source=expressions[key]
            source=design.unitsManager.standardizeExpression(source,record['unit']) if record['unit'] else source
            params.append(parameter)
            values.append(adsk.core.ValueInput.createByString(codec.encode_expression(source)))
            record['expression']=source
            refs[key]=codec.reference(parameter.name)
    else:
        # An ordinary input graph, with no references to other SketchedGears objects.
        shape=distance_input_shape(input_values,prefix)
        with _stage('creating independent distance inputs'):
            compiler,records=create_sketch_inputs(design,sketch,line.startSketchPoint,shape,expressions,DISTANCE_INPUT_KEYS)
        refs={key:compiler.expression(shape.name(key)) for key in DISTANCE_INPUT_KEYS}
    length=f"PI*({refs['module']})*({refs['belt_teeth']})"
    one=f"({refs['module']})*({refs['wheel_one_teeth']})/2"
    two=f"({refs['module']})*({refs['wheel_two_teeth']})/2"
    helpers,circles=[],[]
    previous=None
    for i in range(NEWTON_STEPS+1):
        formula=initial_expression(length,one,two) if i==0 else step_expression(previous,length,one,two)
        if saved:
            with _stage(f'resolving calculation dimension {i+1}'):
                dimension=resolve(design,sketch,saved['helperDimensions'][i])
        else:
            diameter=_SOLVER_CODEC.encode_value(result.iterations[i])
            with _stage(f'creating calculation circle {i+1}'):
                circle=sketch.sketchCurves.sketchCircles.addByCenterRadius(line.startSketchPoint,diameter/2)
                circle.isConstruction=True
                circles.append(circle.entityToken)
            with _stage(f'dimensioning calculation circle {i+1}'):
                # A diameter annotation needs a direction from the centre.
                # Its exact centre gives Fusion a degenerate text position.
                center=line.startSketchPoint.geometry
                text=adsk.core.Point3D.create(center.x+diameter,center.y+diameter,0)
                dimension=sketch.sketchDimensions.addDiameterDimension(circle,text)
        if not dimension or not dimension.parameter:
            raise RuntimeError('Fusion could not create a centre-distance calculation dimension.')
        helpers.append(dimension.entityToken)
        params.append(dimension.parameter)
        values.append(adsk.core.ValueInput.createByString(_SOLVER_CODEC.encode_expression(formula)))
        if not saved:
            with _stage(f'setting calculation expression {i+1}: '+_SOLVER_CODEC.encode_expression(formula)):
                dimension.parameter.expression=_SOLVER_CODEC.encode_expression(formula)
        previous=_SOLVER_CODEC.reference(dimension.parameter.name)
    dimension=output_dimension
    params.append(dimension.parameter);values.append(adsk.core.ValueInput.createByString(guarded_expression(previous,length,one,two)))
    with _stage('applying the calculated length to the line'):
        if not design.modifyParameters(params,values):
            raise RuntimeError('Fusion could not update the line length. Check for conflicting constraints.')
    metadata={'id':identifier,'kind':'timing-distance-line','schema':2,'inputRecords':records,
              'lineToken':line.entityToken,'dimensionToken':dimension.entityToken,
              'helperDimensions':helpers,'helperCircles':saved['helperCircles'] if saved else circles,
              'model':'open-belt-pitch-line-newton-8'}
    sketch.attributes.add(DISTANCE_GROUP,identifier,json.dumps(metadata))
    line.attributes.add(DISTANCE_GROUP,'definition',identifier)
    return result
