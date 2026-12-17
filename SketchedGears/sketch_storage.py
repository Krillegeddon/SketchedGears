"""Persistent sketch-owned inputs and edit operations; never creates User Parameters."""
from .sketch_compute import batched_sketch_compute, pinned
from .input_expressions import is_valid_expression, evaluate_expression

from contextlib import nullcontext
import json
import math

import adsk.core
import adsk.fusion

from .geometry import InlineExpressions
from .local_parameters import InputCodec,STORAGE,literal

from .identity import ATTRIBUTE_GROUP

DISTANCE_GROUP = "SketchedGearsTimingDistance"


def _distance_metadata(metadata):
    metadata.setdefault("prefix","TimingDistance"+metadata["id"])
    metadata.setdefault("name","Distance Line "+metadata["id"][:6])
    metadata.setdefault("storage",STORAGE)
    metadata.setdefault("inputs",{k:v["parameter"] for k,v in metadata["inputRecords"].items()})
    return metadata



def create_sketch_inputs(design,sketch,anchor,shape,expressions,input_keys):
    compiler = InlineExpressions(shape.parameters,[shape.name(k) for k in input_keys])
    records = {}
    for index,(key,spec) in enumerate(zip(input_keys,shape.parameters)):
        codec = InputCodec.for_input(spec.unit,index)
        raw = expressions.get(key,spec.expression)
        source = design.unitsManager.standardizeExpression(raw,spec.unit) if spec.unit else raw
        if not source:
            raise ValueError('Could not standardize input expression: '+key)
        diameter = codec.encode_value(shape.values[spec.name])
        circle = sketch.sketchCurves.sketchCircles.addByCenterRadius(anchor,diameter/2)
        circle.isConstruction = True
        p = anchor.geometry
        dim = sketch.sketchDimensions.addDiameterDimension(circle,
            adsk.core.Point3D.create(p.x+diameter/2,p.y+diameter/2,0))
        if not dim or not dim.parameter:
            raise RuntimeError('Fusion could not create sketch input '+key+'.')
        parameter = dim.parameter
        parameter.name = shape.prefix+'_input_'+key
        parameter.expression = codec.encode_expression(source)
        compiler.bind(spec.name,codec.reference(parameter.name))
        circle.attributes.add(ATTRIBUTE_GROUP,shape.prefix,'input-carrier:'+key)
        records[key] = {'parameter':parameter.name,'unit':spec.unit,'offset':codec.offset,
                        'scale':codec.scale,'expression':source,'dimensionToken':dim.entityToken}
    return compiler,records


def attach_storage(metadata,records,anchor,references=None):
    if records is not None:
        metadata.update(schema=8,storage=STORAGE,inputRecords=records,
                        inputs={k:v['parameter'] for k,v in records.items()},
                        anchorToken=anchor.entityToken,
                        referenceTokens={k:v.entityToken for k,v in (references or {}).items()})
    return metadata


def objects(sketch):
    result = []
    for attr in sketch.attributes.itemsByGroup(ATTRIBUTE_GROUP) or []:
        try:
            metadata = json.loads(attr.value)
        except (ValueError,TypeError):
            continue
        if isinstance(metadata,dict) and metadata.get('storage') == STORAGE:
            result.append(metadata)
    for attr in sketch.attributes.itemsByGroup(DISTANCE_GROUP) or []:
        try:
            metadata = json.loads(attr.value)
        except (ValueError,TypeError):
            continue
        if isinstance(metadata,dict) and metadata.get('kind') == 'timing-distance-line':
            result.append(_distance_metadata(metadata))
    return sorted(result,key=lambda m:m['name'].casefold())


def load_object(sketch,prefix):
    attr = sketch.attributes.itemByName(ATTRIBUTE_GROUP,prefix)
    if not attr and prefix.startswith('TimingDistance'):
        attr = sketch.attributes.itemByName(DISTANCE_GROUP,prefix[len('TimingDistance'):])
        if attr:
            return _distance_metadata(json.loads(attr.value))
    if not attr:
        raise ValueError('This SketchedGears object no longer exists.')
    metadata = json.loads(attr.value)
    if metadata.get('storage') != STORAGE:
        raise ValueError('This object uses legacy User Parameters. Create a new experimental object to use the sketch editor.')
    return metadata


def resolve(design,sketch,token):
    found = design.findEntityByToken(token) or []
    for entity in found:
        parent = getattr(entity,'parentSketch',None)
        native_parent = (getattr(parent,'nativeObject',None) or parent) if parent else None
        native_sketch = getattr(sketch,'nativeObject',None) or sketch
        if entity and entity.isValid and native_parent == native_sketch:
            return entity
    raise ValueError('An original sketch reference was deleted or is unavailable.')


def parameter_for(design,sketch,record):
    # Resolve the dimension, not a token string comparison or a document-global
    # parameter name alone. This survives native model-parameter renaming.
    dimension = resolve(design,sketch,record['dimensionToken'])
    parameter = dimension.parameter
    if not parameter or not parameter.isValid:
        raise ValueError('A sketch input dimension was deleted.')
    return parameter


def read_inputs(design,sketch,metadata):
    values,expressions = {},{}
    for key,record in metadata['inputRecords'].items():
        codec = InputCodec(record['unit'],record['offset'],record['scale'])
        value = codec.decode_value(parameter_for(design,sketch,record).value)
        # Dimensions carry floating-point lengths; keep tooth counts integral.
        if key.endswith('teeth') and math.isclose(value,round(value),abs_tol=1e-8,rel_tol=0):
            value = round(value)
        values[key] = value
        source = record['expression']
        units = design.unitsManager
        if (not is_valid_expression(units,source,record['unit']) or
            not math.isclose(evaluate_expression(units,source,record['unit']),value,rel_tol=1e-8,abs_tol=1e-10)):
            source = literal(value,record['unit'])
        expressions[key] = source
    return values,expressions


def build_edited_shape(design,sketch,metadata,values):
    from .geometry import build_tooth_from_inputs,INPUT_KEYS
    from .rack_geometry import build_rack_from_inputs,RACK_INPUT_KEYS
    from .belt_geometry import build_belt_from_inputs,BELT_INPUT_KEYS,build_timing_wheel_from_inputs,TIMING_WHEEL_INPUT_KEYS
    from .internal_geometry import build_internal_gear_from_inputs,INTERNAL_INPUT_KEYS
    prefix,kind = metadata['prefix'],metadata['kind']
    if kind == 'timing-belt':
        from .belt_arc_geometry import build_arc_belt_from_inputs, ARC_BELT_INPUT_KEYS, ARC_BELT_PROFILE
        if metadata.get('profile') == ARC_BELT_PROFILE:
            resolve(design,sketch,metadata['anchorToken'])
            return build_arc_belt_from_inputs([values[k] for k in ARC_BELT_INPUT_KEYS],prefix)
    if kind == 'timing-cogwheel':
        from .pulley_geometry import build_pulley_from_inputs, PULLEY_INPUT_KEYS, PULLEY_PROFILE
        if metadata.get('profile') == PULLEY_PROFILE:
            resolve(design,sketch,metadata['anchorToken'])
            return build_pulley_from_inputs([values[k] for k in PULLEY_INPUT_KEYS],prefix)
    if kind == 'timing-distance-line':
        from .distance_geometry import distance_input_shape,DISTANCE_INPUT_KEYS
        resolve(design,sketch,metadata['lineToken'])
        return distance_input_shape([values[k] for k in DISTANCE_INPUT_KEYS],prefix)
    if kind == 'rack':
        from .rack_backend import read_references
        refs = {k:resolve(design,sketch,t) for k,t in metadata['referenceTokens'].items()}
        native_sketch = getattr(sketch,'nativeObject',None) or sketch
        frame = read_references(native_sketch,refs['pitch_line'],refs['start'],refs['back'])
        return build_rack_from_inputs([values[k] for k in RACK_INPUT_KEYS],frame.back_height,prefix)
    builder,keys = {'spur-gear':(build_tooth_from_inputs,INPUT_KEYS),
                    'timing-belt':(build_belt_from_inputs,BELT_INPUT_KEYS),
                    'timing-cogwheel':(build_timing_wheel_from_inputs,TIMING_WHEEL_INPUT_KEYS),
                    'internal-gear':(build_internal_gear_from_inputs,INTERNAL_INPUT_KEYS)}[kind]
    resolve(design,sketch,metadata['anchorToken'])
    return builder([values[k] for k in keys],prefix)


PINNED_KINDS = ('spur-gear','internal-gear','timing-cogwheel')


@batched_sketch_compute
def edit_object(design,sketch,prefix,expressions):
    """Only inside an execute transaction. Cancel/validation makes no mutations."""
    metadata = load_object(sketch,prefix)
    values,sources,parameters,encoded = {},{},{},[]
    for key,record in metadata['inputRecords'].items():
        expression = expressions[key]
        unit = record['unit']
        if not is_valid_expression(design.unitsManager,expression,unit):
            raise ValueError('Enter a valid expression for '+key+'.')
        values[key] = evaluate_expression(design.unitsManager,expression,unit)
        source = design.unitsManager.standardizeExpression(expression,unit) if unit else expression
        if not source:
            raise ValueError('Could not standardize input expression: '+key)
        codec = InputCodec(unit,record['offset'],record['scale'])
        sources[key] = source
        parameters[key] = parameter_for(design,sketch,record)
        encoded.append(adsk.core.ValueInput.createByString(codec.encode_expression(source)))
    build_edited_shape(design,sketch,metadata,values)
    # Hold a free gear centre still while Fusion re-solves (see fusion_backend:
    # dimensions are measured from it and the solver may move it instead).
    centre = (resolve(design,sketch,metadata['anchorToken'])
              if metadata['kind'] in PINNED_KINDS and metadata.get('anchorToken') else None)
    with pinned(centre) if centre is not None else nullcontext():
        if not design.modifyParameters(list(parameters.values()),encoded):
            raise RuntimeError('Fusion rejected the sketch input changes; no input values were changed.')
    for key,record in metadata['inputRecords'].items():
        record['expression'] = sources[key]
        record['parameter'] = parameters[key].name
        metadata['inputs'][key] = parameters[key].name
    if metadata['kind'] == 'timing-distance-line':
        sketch.attributes.add(DISTANCE_GROUP,metadata['id'],json.dumps(metadata))
    else:
        sketch.attributes.add(ATTRIBUTE_GROUP,prefix,json.dumps(metadata))
    return metadata
