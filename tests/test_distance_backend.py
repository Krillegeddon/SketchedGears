"""Exercise the actual persistent dimension graph at a fake API boundary."""
import importlib.util
import json
import math
from pathlib import Path
import re
import sys
from types import SimpleNamespace,ModuleType
import unittest
from unittest.mock import patch
import test_timing_links as timing_fixtures
from test_sketch_storage import FakeSketch,Attributes
from test_distance_geometry import evaluate
from SketchedGears.distance_geometry import centre_distance


class NativeParameter:
    def __init__(self,design,name,expression):
        self.design,self.name,self.expression=design,name,expression
        self.isValid=True

    @property
    def value(self):
        params={}
        for entities in self.design.entities.values():
            for entity in entities:
                parameter=getattr(entity,'parameter',None)
                if parameter:params[parameter.name]=parameter
        cache={}
        def value(parameter):
            if parameter.name in cache:return cache[parameter.name]
            needed=set(re.findall(r'\b[A-Za-z_][A-Za-z0-9_]*\b',parameter.expression)) & params.keys()
            result=evaluate(parameter.expression,{name:value(params[name]) for name in needed})
            cache[parameter.name]=result
            return result
        return value(self)


class DimensionList(list):
    def __init__(self,sketch):super().__init__();self.sketch=sketch
    def add(self,expression,**kwargs):
        token=self.sketch.entityToken+'native'+str(len(self))
        dimension=SimpleNamespace(parameter=NativeParameter(self.sketch.design,token,expression),
            entityToken=token,parentSketch=self.sketch,isValid=True,isDriving=True,**kwargs)
        self.append(dimension);self.sketch.design.entities[token]=[dimension]
        return dimension
    def addDiameterDimension(self,circle,position):
        center=circle.anchor.geometry
        if math.hypot(position.x-center.x,position.y-center.y)<=circle.radius:
            raise RuntimeError('Diameter text must be outside its circle, not at the centre.')
        return self.add(f'{circle.radius*2} cm')
    def addDistanceDimension(self,one,two,orientation,position,driving):
        return self.add('5 cm',linear=True,entityOne=one,entityTwo=two,orientation=orientation)


class Layout(FakeSketch):
    def __init__(self,design):
        super().__init__(design)
        self.sketchDimensions=DimensionList(self)
    def circle(self,anchor,radius):
        result=super().circle(anchor,radius)
        result.anchor=anchor
        result.entityToken=self.entityToken+'circle'+str(len(self.circles))
        return result


class DistanceBackendTests(unittest.TestCase):
    def setUp(self):
        fixture=timing_fixtures.TimingLinksTests();fixture.setUp()
        self.store,self.design,self.source,self.wheel=fixture.store,fixture.design,fixture.source,fixture.target
        self.layout=Layout(self.design)
        self.design.designType='parametric'
        start=self.layout.anchor;start.isFixed=True
        end=SimpleNamespace(geometry=SimpleNamespace(x=5,y=0,z=0),isFixed=False)
        self.line=SimpleNamespace(startSketchPoint=start,endSketchPoint=end,parentSketch=self.layout,
            isFixed=False,isReference=False,length=5,entityToken='line',attributes=Attributes(),isConstruction=True,isValid=True)
        self.design.entities['line']=[self.line]
        self.values=(.2,64,12,24)
        self.expressions=dict(module='2 mm',belt_teeth='64',wheel_one_teeth='12',wheel_two_teeth='24')
        adsk,core,fusion=(ModuleType(n) for n in ('adsk','adsk.core','adsk.fusion'))
        adsk.core,adsk.fusion=core,fusion
        core.Point3D=SimpleNamespace(create=lambda x,y,z:SimpleNamespace(x=x,y=y,z=z))
        core.ValueInput=SimpleNamespace(createByString=lambda value:value)
        fusion.DesignTypes=SimpleNamespace(ParametricDesignType='parametric')
        fusion.DimensionOrientations=SimpleNamespace(AlignedDimensionOrientation='aligned')
        fusion.SketchLinearDimension=SimpleNamespace(cast=lambda value:value if getattr(value,'linear',False) else None)
        spec=importlib.util.spec_from_file_location('SketchedGears._distance_test',Path(__file__).resolve().parents[1]/'SketchedGears'/'distance_backend.py')
        self.backend=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{'adsk':adsk,'adsk.core':core,'adsk.fusion':fusion,
             'SketchedGears.sketch_storage':self.store}):
            spec.loader.exec_module(self.backend)
        self.modules={'SketchedGears.distance_backend':self.backend}

    def output(self):
        metadata=self.backend.line_definition(self.layout,self.line)
        return self.store.resolve(self.design,self.layout,metadata['dimensionToken']).parameter

    def test_creation_links_line_without_user_parameters_or_construction_changes(self):
        result=self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        self.assertAlmostEqual(self.output().value,result.centre,places=10)
        self.assertEqual(len(self.layout.circles),13)
        self.assertTrue(self.line.isConstruction)
        entries=self.store.objects(self.layout)
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0]['kind'],'timing-distance-line')

    def test_generic_editor_changes_distance_without_recreating_dimensions(self):
        self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        entry=self.store.objects(self.layout)[0]
        before=[d.entityToken for d in self.layout.sketchDimensions]
        changed=dict(self.expressions,belt_teeth='80')
        saved=self.store.edit_object(self.design,self.layout,entry['prefix'],changed)
        self.assertEqual(saved['inputRecords']['belt_teeth']['expression'],'80')
        self.assertEqual(before,[d.entityToken for d in self.layout.sketchDimensions])
        self.assertAlmostEqual(self.output().value,centre_distance(math.pi*.2*80,1.2,2.4).centre)
        self.assertEqual(len(self.store.objects(self.layout)),1)
        with self.assertRaisesRegex(ValueError,'belt is too short'):
            self.store.edit_object(self.design,self.layout,entry['prefix'],dict(changed,belt_teeth='16'))
        self.assertEqual(self.store.load_object(self.layout,entry['prefix'])['inputRecords']['belt_teeth']['expression'],'80')

    def test_native_failure_identifies_operation_and_preserves_traceback(self):
        with patch.object(self.layout.sketchDimensions,'addDistanceDimension',
                          side_effect=RuntimeError('3 : Some input argument is invalid.')):
            with self.assertRaisesRegex(RuntimeError,'line length dimension') as caught:
                self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        self.assertIn('Some input argument is invalid',str(caught.exception))
        self.assertIsNotNone(caught.exception.__cause__)
        self.assertEqual(len(self.layout.circles),0)

    def test_existing_line_relinks_without_creating_more_dimensions(self):
        self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        before=[d.entityToken for d in self.layout.sketchDimensions]
        self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        self.assertEqual(before,[d.entityToken for d in self.layout.sketchDimensions])
        self.assertEqual(len(self.layout.circles),13)

    def test_own_input_changes_recompute_graph_without_callbacks(self):
        self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        original=self.output();initial=original.value
        metadata=self.backend.line_definition(self.layout,self.line)
        record=metadata['inputRecords']['belt_teeth']
        from SketchedGears.local_parameters import InputCodec
        codec=InputCodec(record['unit'],record['offset'],record['scale'])
        parameter=self.store.parameter_for(self.design,self.layout,record)
        parameter.expression=codec.encode_expression('80')
        self.assertGreater(original.value,initial)
        import math
        self.assertAlmostEqual(original.value,centre_distance(math.pi*.2*80,1.2,2.4).centre,places=10)
        self.assertNotIn('sources',metadata)

    def test_shared_user_parameter_expressions_drive_line_without_any_source_objects(self):
        # No belt or wheel definitions exist. User Parameters are supplied by the user.
        for name,expression in (('DriveModule','0.2 cm'),('BeltTeeth','64'),('SmallTeeth','12'),('LargeTeeth','24')):
            parameter=NativeParameter(self.design,name,expression)
            self.design.entities['user_'+name]=[SimpleNamespace(parameter=parameter)]
        expressions=dict(module='DriveModule',belt_teeth='BeltTeeth',
                         wheel_one_teeth='SmallTeeth',wheel_two_teeth='LargeTeeth')
        self.backend.create_distance_line(self.design,self.layout,self.line,self.values,expressions)
        import math
        output=self.output()
        self.assertAlmostEqual(output.value,centre_distance(math.pi*.2*64,1.2,2.4).centre)
        self.design.entities['user_BeltTeeth'][0].parameter.expression='80'
        self.design.entities['user_DriveModule'][0].parameter.expression='0.15 cm'
        self.assertAlmostEqual(output.value,centre_distance(math.pi*.15*80,.9,1.8).centre)
        metadata=self.backend.line_definition(self.layout,self.line)
        self.assertEqual(metadata['inputRecords']['module']['expression'],'DriveModule')
        self.assertNotIn('sources',metadata)

    def test_rerun_edits_own_inputs_without_recreating_geometry(self):
        self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        before=[d.entityToken for d in self.layout.sketchDimensions]
        expressions=dict(self.expressions,belt_teeth='80')
        self.backend.create_distance_line(self.design,self.layout,self.line,(.2,80,12,24),expressions)
        self.assertEqual(before,[d.entityToken for d in self.layout.sketchDimensions])
        import math
        self.assertAlmostEqual(self.output().value,centre_distance(math.pi*.2*80,1.2,2.4).centre)

    def test_short_belt_rejected_before_mutation(self):
        with self.assertRaisesRegex(ValueError,'belt is too short'):
            self.backend.create_distance_line(self.design,self.layout,self.line,(.2,16,12,24),self.expressions)
        self.assertEqual(len(self.layout.circles),0)

    def test_fixed_reference_and_dimension_conflicts_are_reported(self):
        self.line.isFixed=True
        with self.assertRaisesRegex(ValueError,'fixed'):
            self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        self.line.isFixed=False;self.line.isReference=True
        with self.assertRaisesRegex(ValueError,'reference'):
            self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        self.line.isReference=False
        self.layout.sketchDimensions.addDistanceDimension(self.line.startSketchPoint,self.line.endSketchPoint,'horizontal',None,True)
        with self.assertRaisesRegex(ValueError,'horizontal/vertical'):
            self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        self.assertEqual(len(self.layout.circles),0)

    def test_missing_saved_dimensions_identify_the_failed_reference(self):
        self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
        metadata=self.backend.line_definition(self.layout,self.line)
        cases=[(metadata['dimensionToken'],'line length dimension'),
               (metadata['inputRecords']['module']['dimensionToken'],'Pitch input dimension'),
               (metadata['helperDimensions'][0],'calculation dimension 1')]
        for token,label in cases:
            with self.subTest(reference=label):
                original=self.design.entities.pop(token)
                before=len(self.layout.circles)
                try:
                    with self.assertRaisesRegex(ValueError,label):
                        self.backend.create_distance_line(self.design,self.layout,self.line,self.values,self.expressions)
                    self.assertEqual(len(self.layout.circles),before)
                finally:
                    self.design.entities[token]=original
