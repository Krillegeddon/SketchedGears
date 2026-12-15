"""Exercise the real belt creator against an API boundary, not a Fusion solver."""
import importlib.util
import json
import math
from pathlib import Path
import sys
from types import ModuleType,SimpleNamespace as NS
import unittest
from unittest.mock import patch

from test_local_parameters import calculate
from test_sketch_storage import Attributes,FakeDesign,FakeSketch,load_storage
from SketchedGears.belt_arc_geometry import ARC_BELT_PROFILE,build_arc_belt


class Parameter:
    isValid=True
    def __init__(self,design,value=0):
        self.design=design
        self.name='d'+str(len(design.parameters)+1)
        self.expression=f'{value:.17g} cm'
        design.parameters.append(self)
    @property
    def value(self):
        env=dict(self.design.shared)
        for p in self.design.parameters:
            value=calculate(p.expression,env)
            if p is self:return value
            env[p.name]=value


class Point:
    def __init__(self,sketch,position):
        self.parentSketch=sketch;self.geometry=position
        self.attributes=Attributes();self.isValid=True
        self.entityToken='point'+str(len(sketch.points))
        sketch.points.append(self)
        sketch.design.entities[self.entityToken]=[self]
    @property
    def isFixed(self):return False
    @isFixed.setter
    def isFixed(self,value):raise AssertionError('The creator must not fix placement.')


class Curves:
    def __init__(self,sketch):self.sketch=sketch
    def addByTwoPoints(self,a,b):return self.sketch.curve('line',a,b)
    def addByCenterRadius(self,center,radius):
        return self.sketch.curve('circle',center=center,radius=radius)
    def addByCenterStartSweep(self,center,start,sweep):
        if not isinstance(start,Point):start=Point(self.sketch,start)
        o=center.geometry;p=start.geometry
        x,y=p.x-o.x,p.y-o.y
        end=Point(self.sketch,NS(x=o.x+x*math.cos(sweep)-y*math.sin(sweep),
                               y=o.y+x*math.sin(sweep)+y*math.cos(sweep),z=0))
        return self.sketch.curve('arc',start,end,center,math.hypot(x,y),sweep)


class Dimensions:
    def __init__(self,sketch):self.sketch=sketch
    def add(self,typ,entities,value):
        dim=NS(kind=typ,entities=entities,parameter=Parameter(self.sketch.design,value),
               parentSketch=self.sketch,isValid=True,entityToken='dim'+str(len(self.sketch.dimensions)))
        self.sketch.dimensions.append(dim)
        self.sketch.design.entities[dim.entityToken]=[dim]
        return dim
    def addDiameterDimension(self,circle,position):return self.add('diameter',(circle,),2*circle.radius)
    def addRadialDimension(self,arc,position):return self.add('radius',(arc,),arc.radius)
    def addAngularDimension(self,a,b,position):
        return self.add('angle',(a,b,position),0)
    def addDistanceDimension(self,a,b,orientation,position):
        if orientation!='aligned':raise AssertionError('No coordinate dimensions belong in an arc belt.')
        return self.add('aligned',(a,b),math.dist((a.geometry.x,a.geometry.y),(b.geometry.x,b.geometry.y)))


class Constraints:
    def __init__(self,sketch):self.sketch=sketch;self.calls=[];self.patterns=[]
    def addVertical(self,line):self.calls.append(('vertical',line));return object()
    def addEqual(self,a,b):self.calls.append(('equal',a,b));return object()
    def createCircularPatternInput(self,seed,center):return NS(seed=seed,center=center)
    def addCircularPattern(self,pattern):self.patterns.append(pattern);return object()


class Sketch(FakeSketch):
    def __init__(self,design):
        super().__init__(design)
        self.points=[];self.curves=[]
        self.anchor=Point(self,NS(x=1,y=2,z=0))
        collection=Curves(self)
        self.sketchCurves=NS(sketchLines=collection,sketchArcs=collection,sketchCircles=collection)
        self.sketchDimensions=Dimensions(self)
        self.geometricConstraints=Constraints(self)
        self.sketchPoints=NS(add=lambda p:Point(self,p))
    def curve(self,typ,a=None,b=None,center=None,radius=None,sweep=None):
        c=NS(kind=typ,startSketchPoint=a,endSketchPoint=b,centerSketchPoint=center,
             radius=radius,sweep=sweep,isConstruction=False,attributes=Attributes(),
             parentSketch=self,isValid=True,entityToken='curve'+str(len(self.curves)))
        self.design.entities[c.entityToken]=[c]
        self.curves.append(c);return c


class ArcBeltBackendTests(unittest.TestCase):
    def setUp(self):
        self.storage=load_storage()
        self.design=FakeDesign();self.design.designType='parametric';self.design.allParameters=[]
        self.design.parameters=[];self.design.shared={}
        self.design.unitsManager.evaluateExpression=lambda e,u:calculate(e,self.design.shared)
        self.sketch=Sketch(self.design)
        adsk,core,fusion=(ModuleType(n) for n in ('adsk','adsk.core','adsk.fusion'))
        adsk.core,adsk.fusion=core,fusion
        core.Point3D=NS(create=lambda x,y,z:NS(x=x,y=y,z=z))
        core.ValueInput=NS(createByString=lambda s:s)
        fusion.DesignTypes=NS(ParametricDesignType='parametric')
        fusion.DimensionOrientations=NS(AlignedDimensionOrientation='aligned')
        fb=ModuleType('SketchedGears.fusion_backend');fb.ATTRIBUTE_GROUP='SketchedGears'
        def prepare(design,sketch,anchor,shape,expressions,keys,local):
            self.assertTrue(local)
            return self.storage.create_sketch_inputs(design,sketch,anchor,shape,expressions,keys)
        fb.prepare_inputs=prepare
        self.modules={'adsk':adsk,'adsk.core':core,'adsk.fusion':fusion,
                      'SketchedGears.fusion_backend':fb,'SketchedGears.sketch_storage':self.storage}
        spec=importlib.util.spec_from_file_location('SketchedGears._arc_backend_test',
            Path(__file__).resolve().parents[1]/'SketchedGears'/'belt_backend.py')
        self.backend=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,self.modules):spec.loader.exec_module(self.backend)

    def create(self,values=(60,.5/math.pi,.2,.12),expressions=None):
        with patch.dict(sys.modules,self.modules):
            return self.backend.create_belt(self.design,self.sketch,self.sketch.anchor,
                                             values,expressions or {},'Belt')

    def test_native_four_curve_topology_three_guides_and_shared_endpoints(self):
        self.create()
        s=self.sketch;p=s.geometricConstraints.patterns[0]
        self.assertEqual([c.kind for c in p.seed],['arc','line','arc','line'])
        root,left,tip,right=p.seed
        self.assertIs(root.centerSketchPoint,s.anchor)
        self.assertIs(tip.centerSketchPoint,s.anchor)
        self.assertIs(root.endSketchPoint,left.startSketchPoint)
        self.assertIs(left.endSketchPoint,tip.startSketchPoint)
        self.assertIs(tip.endSketchPoint,right.startSketchPoint)
        self.assertIs(p.center,s.anchor)
        self.assertEqual(sum(c.kind=='line' and c.isConstruction for c in s.curves),3)
        self.assertEqual(sum(c.kind=='line' and not c.isConstruction for c in s.curves),2)
        self.assertEqual(len([d for d in s.dimensions if d.kind=='angle']),2)
        self.assertEqual(len([d for d in s.dimensions if d.kind=='radius']),2)
        self.assertEqual(len([d for d in s.dimensions if d.kind=='aligned']),1)
        self.assertFalse(s.anchor.isFixed)
        self.assertFalse(s.isComputeDeferred)
        tag=s.attributes.itemByName('SketchedGears','Belt')
        meta=json.loads(tag.value)
        self.assertEqual(meta['profile'],ARC_BELT_PROFILE)
        self.assertEqual(len(meta['inputRecords']),5)
        self.assertEqual(len(meta['masterTokens']),4)
        outer=next(c for c in s.curves if c.attributes.itemByName('SketchedGears','Belt') and
                   c.attributes.itemByName('SketchedGears','Belt').value=='outer-circle')
        self.assertFalse(outer.isConstruction)

    def test_saved_drivers_update_all_inputs_without_replacing_geometry(self):
        self.create()
        s=self.sketch;identity=list(s.curves)
        for count,pitch,t,h,angle in ((100,.5,.3,.12,20),(225,.5,.2,.12,20),
                                     (285,.6,.2,.09,30),(8,.5,.2,.12,0),(512,.5,.3,.12,10)):
            expressions=dict(teeth=str(count),module=f'{pitch/math.pi} cm',thickness=f'{t} cm',
                             tooth_height=f'{h} cm',flank_angle=f'{angle} deg')
            self.storage.edit_object(self.design,s,'Belt',expressions)
            expected=build_arc_belt(count,pitch/math.pi,t,h,math.radians(angle))
            radii=[d.parameter.value for d in s.dimensions if d.kind=='radius']
            self.assertAlmostEqual(radii[0],expected.values[expected.name('root_radius')])
            self.assertAlmostEqual(radii[1],expected.values[expected.name('tip_radius')])
            self.assertAlmostEqual(next(d.parameter.value for d in s.dimensions if d.kind=='aligned'),
                                   expected.values[expected.name('flank_length')])
            self.assertEqual(calculate(s.geometricConstraints.patterns[0].quantity,
                                      {p.name:p.value for p in self.design.parameters}),count)
            for d in s.dimensions:
                if d.kind=='angle':self.assertAlmostEqual(d.parameter.value,math.pi/count)
            self.assertEqual(s.curves,identity)
            metadata=self.storage.load_object(s,'Belt')
            shape=self.storage.build_edited_shape(self.design,s,metadata,
                                                  self.storage.read_inputs(self.design,s,metadata)[0])
            self.assertAlmostEqual(shape.material_area,expected.material_area)

    def test_invalid_angle_is_rejected_before_any_geometry_is_added(self):
        with self.assertRaises(ValueError):self.create((60,.5/math.pi,.2,.12,math.pi/2))
        self.assertFalse(self.sketch.curves)
        self.assertFalse(self.sketch.isComputeDeferred)

    def test_shared_parameter_sources_survive_storage(self):
        self.design.shared={'DrivePitch':.5,'RootFlank':math.radians(25)}
        self.create((60,.5/math.pi,.2,.12,math.radians(25)),
                    {'module':'DrivePitch / PI','flank_angle':'RootFlank'})
        meta=self.storage.load_object(self.sketch,'Belt')
        _,sources=self.storage.read_inputs(self.design,self.sketch,meta)
        self.assertEqual(sources['module'],'DrivePitch / PI')
        self.assertEqual(sources['flank_angle'],'RootFlank')
