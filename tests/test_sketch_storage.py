"""Execute real storage code at a fake API boundary; not a Fusion solver test."""
import importlib.util
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace,ModuleType
import unittest
from unittest.mock import patch

from SketchedGears.geometry import build_tooth,INPUT_KEYS
from SketchedGears.rack_geometry import build_rack,RACK_INPUT_KEYS
from SketchedGears.belt_geometry import build_belt,BELT_INPUT_KEYS
from SketchedGears.internal_geometry import build_internal_gear,INTERNAL_INPUT_KEYS
from test_local_parameters import calculate


class Attributes:
    def __init__(self):
        self.data = {}

    def add(self,group,name,value):
        item = SimpleNamespace(value=value)
        self.data[group,name] = item
        return item

    def itemByName(self,group,name):
        return self.data.get((group,name))

    def itemsByGroup(self,group):
        return [v for (g,n),v in self.data.items() if g == group]


class Parameter:
    def __init__(self):
        self.name = ''
        self.expression = ''
        self.isValid = True

    @property
    def value(self):
        return calculate(self.expression,{})


class FakeDesign:
    def __init__(self):
        self.entities = {}
        self.timeline = SimpleNamespace(markerPosition=1)
        self.accept_changes = True
        self.unitsManager = SimpleNamespace(standardizeExpression=lambda e,u:e,
            isValidExpression=lambda e,u:True,evaluateExpression=lambda e,u:calculate(e,{}))
        self.userParameters = SimpleNamespace(add=self.forbid_user_parameter)
        self.changed = 0

    def forbid_user_parameter(self,*args,**kwargs):
        raise AssertionError('The sketch-local path must not create a User Parameter.')

    def findEntityByToken(self,token):
        return self.entities.get(token,[])

    def findAttributes(self,group,name):
        found=[]
        for entities in self.entities.values():
            for sketch in entities:
                if not hasattr(sketch,'sketchDimensions'):continue
                for (g,n),attribute in sketch.attributes.data.items():
                    if g==group and (not name or n==name):
                        attribute.parent=sketch
                        found.append(attribute)
        return found

    def modifyParameters(self,parameters,values):
        if not self.accept_changes:
            return False
        self.changed += 1
        for p,v in zip(parameters,values):
            p.expression = v
        return True


class FakeSketch:
    def __init__(self,design):
        self.isComputeDeferred = False
        self.timelineObject = SimpleNamespace(index=0)
        self.attributes = Attributes()
        self.entityToken = 'sketch'+str(len(design.entities))
        self.name = self.entityToken
        self.isValid = True
        design.entities[self.entityToken] = [self]
        self.circles,self.dimensions = [],[]
        self.design = design
        self.sketchCurves = SimpleNamespace(sketchCircles=SimpleNamespace(addByCenterRadius=self.circle))
        self.sketchDimensions = SimpleNamespace(addDiameterDimension=self.dimension)
        self.anchor = SimpleNamespace(geometry=SimpleNamespace(x=0,y=0,z=0),entityToken=self.entityToken+'anchor',
                                      parentSketch=self,isValid=True)
        design.entities[self.anchor.entityToken] = [self.anchor]

    def circle(self,anchor,radius):
        result = SimpleNamespace(attributes=Attributes(),isConstruction=False,radius=radius)
        self.circles.append(result)
        return result

    def dimension(self,circle,position):
        result = SimpleNamespace(parameter=Parameter(),entityToken=self.entityToken+'dim'+str(len(self.dimensions)),
                                  parentSketch=self,isValid=True)
        self.dimensions.append(result)
        self.design.entities[result.entityToken] = [result]
        return result


def load_storage():
    adsk,core,fusion = (ModuleType(n) for n in ('adsk','adsk.core','adsk.fusion'))
    adsk.core,adsk.fusion = core,fusion
    core.Point3D = SimpleNamespace(create=lambda x,y,z:SimpleNamespace(x=x,y=y,z=z))
    core.ValueInput = SimpleNamespace(createByString=lambda value:value)
    spec = importlib.util.spec_from_file_location('SketchedGears._storage_under_test',
        Path(__file__).resolve().parents[1]/'SketchedGears'/'sketch_storage.py')
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules,{'adsk':adsk,'adsk.core':core,'adsk.fusion':fusion}):
        spec.loader.exec_module(module)
    return module


class SketchStorageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = load_storage()

    def make_object(self,shape=None,kind='spur-gear',keys=INPUT_KEYS):
        design = FakeDesign();sketch = FakeSketch(design)
        shape = shape or build_tooth(24,.1,.004,prefix='Example')
        compiler,records = self.storage.create_sketch_inputs(design,sketch,sketch.anchor,shape,{},keys)
        metadata = {'kind':kind,'prefix':shape.prefix,'name':shape.prefix}
        self.storage.attach_storage(metadata,records,sketch.anchor)
        sketch.attributes.add('SketchedGears',shape.prefix,json.dumps(metadata))
        return design,sketch,metadata,compiler

    def test_all_four_creators_store_only_native_dimensions(self):
        for shape,kind,keys in ((build_tooth(24,.1,.004),'spur-gear',INPUT_KEYS),
                               (build_rack(10,.1,.5),'rack',RACK_INPUT_KEYS),
                               (build_belt(64,.1,.1,.06),'timing-belt',BELT_INPUT_KEYS),
                               (build_internal_gear(64,.1,.015),'internal-gear',INTERNAL_INPUT_KEYS)):
            design,sketch,metadata,compiler = self.make_object(shape,kind,keys)
            self.assertEqual(len(sketch.dimensions),len(keys))
            self.assertTrue(all(c.isConstruction for c in sketch.circles))
            self.assertEqual(len(self.storage.objects(sketch)),1)
            values,_ = self.storage.read_inputs(design,sketch,metadata)
            for key in keys:
                self.assertAlmostEqual(values[key],shape.values[shape.name(key)])
                expression = compiler.expression(shape.name(key))
                env = {d.parameter.name:d.parameter.value for d in sketch.dimensions}
                self.assertAlmostEqual(calculate(expression,env),values[key])

    def test_edit_updates_in_place_and_metadata_survives_json_round_trip(self):
        design,sketch,metadata,_ = self.make_object()
        before = [d.entityToken for d in sketch.dimensions]
        expressions = {k:r['expression'] for k,r in metadata['inputRecords'].items()}
        expressions.update(teeth='40',module='2 mm',pressure_angle='25 deg',backlash='0.05 mm')
        self.storage.edit_object(design,sketch,'Example',expressions)
        saved = self.storage.load_object(sketch,'Example')
        values,sources = self.storage.read_inputs(design,sketch,saved)
        self.assertEqual(values['teeth'],40)
        self.assertAlmostEqual(values['module'],.2)
        self.assertEqual(sources['module'],'2 mm')
        self.assertEqual(before,[d.entityToken for d in sketch.dimensions])
        self.assertEqual(design.changed,1)

    def test_invalid_shape_and_failed_batch_leave_values_and_metadata_unchanged(self):
        design,sketch,metadata,_ = self.make_object()
        sources = {k:r['expression'] for k,r in metadata['inputRecords'].items()}
        original = [d.parameter.expression for d in sketch.dimensions]
        attr = sketch.attributes.itemByName('SketchedGears','Example')
        saved = attr.value
        with self.assertRaises(ValueError):
            self.storage.edit_object(design,sketch,'Example',sources|{'teeth':'2'})
        self.assertEqual(design.changed,0)
        design.accept_changes = False
        with self.assertRaisesRegex(RuntimeError,'rejected'):
            self.storage.edit_object(design,sketch,'Example',sources|{'teeth':'40'})
        self.assertEqual([d.parameter.expression for d in sketch.dimensions],original)
        self.assertEqual(attr.value,saved)

    def test_missing_dimensions_and_references_are_reported(self):
        design,sketch,metadata,_ = self.make_object()
        record = metadata['inputRecords']['teeth']
        design.entities[record['dimensionToken']] = []
        with self.assertRaisesRegex(ValueError,'deleted or is unavailable'):
            self.storage.read_inputs(design,sketch,metadata)
        with self.assertRaises(ValueError):
            self.storage.resolve(design,sketch,'missing')

    def test_parameter_renaming_uses_entity_resolution_and_manual_values_are_live(self):
        design,sketch,metadata,_ = self.make_object()
        parameter = sketch.dimensions[0].parameter
        parameter.name = 'ManuallyRenamedDimension'
        record = metadata['inputRecords']['teeth']
        from SketchedGears.local_parameters import InputCodec
        parameter.expression = InputCodec(record['unit'],record['offset'],record['scale']).encode_expression('30')
        values,expressions = self.storage.read_inputs(design,sketch,metadata)
        self.assertEqual(values['teeth'],30)
        self.assertEqual(expressions['teeth'],'30')
