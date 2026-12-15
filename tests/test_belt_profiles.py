"""Exercise profile intent and rebinding without simulating Fusion's solver."""
import json
from types import SimpleNamespace as NS
import unittest
from SketchedGears import belt_profiles as profiles
from SketchedGears.identity import ATTRIBUTE_GROUP


class Items(list):
    @property
    def count(self): return len(self)
    def item(self, i): return self[i]


class Attributes:
    def __init__(self): self.data = {}
    def add(self, group, name, value):
        item = NS(name=name, value=value)
        item.deleteMe = lambda:self.data.pop((group,name),None)
        self.data[group,name] = item
        return item
    def itemByName(self, group, name): return self.data.get((group,name))
    def itemsByGroup(self, group): return [v for (g,n),v in self.data.items() if g==group]


class Sketch:
    def __init__(self):
        self.attributes = Attributes()
        self.entityToken = 'sketch'
        self.isValid = True
        self.profiles = []


class Profile:
    def __init__(self, sketch, outer, inner=None):
        self.parentSketch = sketch
        self.profileLoops = Items([NS(isOuter=True,profileCurves=Items([NS(sketchEntity=outer)]))])
        if inner is not None:
            self.profileLoops.append(NS(isOuter=False,profileCurves=Items([NS(sketchEntity=inner)])))


class Feature:
    def __init__(self, profile):
        self._profile = profile
        self.attributes = Attributes()
        self.isValid = self.isSolid = True
        self.operation = 'new-body'
        self.timelineObject = NS(index=5)
        self.assignments = 0
        self.fail_assignment = False
    @property
    def profile(self): return self._profile
    @profile.setter
    def profile(self, value):
        if self.fail_assignment: raise RuntimeError('Native profile assignment failed')
        self.assignments += 1
        self._profile = value


class BeltProfileTests(unittest.TestCase):
    def setUp(self):
        self.sketch = Sketch()
        self.outer = NS(attributes=Attributes())
        self.outer.attributes.add(ATTRIBUTE_GROUP,'Belt','outer-circle')
        self.master = NS(attributes=Attributes())
        self.master.attributes.add(ATTRIBUTE_GROUP,'Belt','timing-belt-master-tooth')
        self.ring = Profile(self.sketch,self.outer,self.master)
        self.disk = Profile(self.sketch,self.outer)
        self.sketch.profiles = [self.ring,self.disk]
        self.feature = Feature(self.ring)
        self.dimensions = {}
        records = {}
        for key,value,offset,scale in (('teeth',60,.05,.01),('module',.5/3.141592653589793,.1,1),
                                       ('thickness',.2,.15,1),('tooth_height',.12,.2,1)):
            self.dimensions[key] = NS(isValid=True,parentSketch=self.sketch,parameter=NS(value=offset+value*scale))
            records[key] = dict(dimensionToken=key,offset=offset,scale=scale)
        self.sketch.attributes.add(ATTRIBUTE_GROUP,'Belt',json.dumps({'kind':'timing-belt','inputRecords':records}))
        self.design = NS(timeline=NS(markerPosition=10),allComponents=[NS(features=NS(extrudeFeatures=[self.feature]))])
        self.design.findEntityByToken=lambda t:[self.sketch] if t=='sketch' else [self.dimensions[t]] if t in self.dimensions else []
        self.fusion = NS(Profile=NS(cast=lambda p:p if isinstance(p,Profile) else None),
                         Sketch=NS(cast=lambda p:p if isinstance(p,Sketch) else None),
                         FeatureOperations=NS(NewBodyFeatureOperation='new-body'))
        self.core = NS(ObjectCollection=NS(cast=lambda p:p if isinstance(p,Items) else None))
        self.fusion.DimensionOrientations=NS(HorizontalDimensionOrientation='h',VerticalDimensionOrientation='v',AlignedDimensionOrientation='a')

    def sync(self): return profiles.sync_belt_profiles(self.design,self.fusion,self.core)
    def change_teeth(self): self.dimensions['teeth'].parameter.value = 1.05

    def test_confirmed_ring_is_captured_without_changing_feature(self):
        self.assertEqual(self.sync()['captured'],1)
        self.assertEqual(self.feature.assignments,0)
        self.assertEqual(self.sync()['rebound'],0)

    def test_60_to_100_restores_ring_on_same_extrude(self):
        self.sync()
        self.change_teeth()
        self.feature._profile = self.disk  # Native topology tracking lost the inner boundary.
        original = self.feature
        result = self.sync()
        self.assertEqual(result['errors'],[])
        self.assertEqual(result['rebound'],1)
        self.assertIs(self.feature,original)
        self.assertIs(self.feature.profile,self.ring)
        self.assertEqual(self.design.timeline.markerPosition,10)
        self.assertEqual(self.sync()['rebound'],0)
        self.assertEqual(self.feature.assignments,1)

    def test_input_change_refreshes_even_if_profile_getter_still_claims_ring(self):
        self.sync();self.change_teeth()
        self.assertEqual(self.sync()['rebound'],1)
        self.assertEqual(self.feature.assignments,1)

    def test_new_flank_angle_input_also_refreshes_bound_extrude(self):
        attr=self.sketch.attributes.itemByName(ATTRIBUTE_GROUP,'Belt')
        metadata=json.loads(attr.value)
        metadata['inputRecords']['flank_angle']=dict(dimensionToken='angle',offset=.25,scale=.01)
        attr.value=json.dumps(metadata)
        angle=NS(isValid=True,parentSketch=self.sketch,parameter=NS(value=.25+.01*.349))
        original=self.design.findEntityByToken
        self.design.findEntityByToken=lambda t:[angle] if t=='angle' else original(t)
        self.sync()
        angle.parameter.value=.25+.01*.436
        self.assertEqual(self.sync()['rebound'],1)
        self.assertEqual(self.feature.assignments,1)

    def test_unbound_disk_is_not_guessed_to_be_a_belt(self):
        self.feature._profile=self.disk
        self.assertEqual(self.sync()['captured'],0)
        self.assertEqual(self.feature.assignments,0)

    def test_manual_selection_change_without_input_change_detaches(self):
        self.sync();self.feature._profile=self.disk
        self.assertEqual(self.sync()['detached'],1)
        self.assertIs(self.feature.profile,self.disk)
        self.assertEqual(self.feature.assignments,0)

    def test_multi_profile_and_cut_operations_are_left_alone(self):
        self.sync();self.change_teeth()
        self.feature._profile=Items([self.ring,self.disk])
        self.assertEqual(self.sync()['detached'],1)
        self.assertEqual(self.feature.assignments,0)
        self.feature._profile=self.ring;self.feature.operation='cut'
        self.assertEqual(self.sync()['captured'],0)

    def test_ambiguous_ring_does_not_assign_and_restores_timeline(self):
        self.sync();self.change_teeth()
        self.sketch.profiles.append(Profile(self.sketch,self.outer,self.master))
        self.assertIn('exactly one',self.sync()['errors'][0])
        self.assertEqual(self.feature.assignments,0)
        self.assertEqual(self.design.timeline.markerPosition,10)

    def test_assignment_failure_restores_timeline_and_keeps_old_binding(self):
        self.sync();self.change_teeth();self.feature.fail_assignment=True
        result=self.sync()
        self.assertIn('Native profile assignment failed',result['errors'][0])
        self.assertEqual(self.design.timeline.markerPosition,10)
        binding=self.feature.attributes.itemByName(profiles.BINDING_GROUP,profiles.BINDING_KEY)
        self.assertEqual(json.loads(binding.value)['inputs'][0],60)

    def test_explicit_repair_can_fix_existing_unbound_disk(self):
        self.feature._profile=self.disk
        profiles.rebind_ring(self.design,self.feature,self.sketch,'Belt')
        self.assertIs(self.feature.profile,self.ring)
        self.assertEqual(self.feature.assignments,1)
        self.assertEqual(self.sync()['rebound'],0)

    def test_other_circle_hole_is_not_captured_as_tooth_contour(self):
        self.feature._profile=Profile(self.sketch,self.outer,NS(attributes=Attributes()))
        self.assertEqual(self.sync()['captured'],0)

    def test_controller_runs_profile_refresh_even_when_coordinate_dimensions_match(self):
        from SketchedGears.recompute_guard import Controller
        self.sync();self.change_teeth();self.feature._profile=self.disk
        self.design.findAttributes=lambda *args:[]
        self.design.computes=0
        def compute():self.design.computes+=1;return True
        self.design.computeAll=compute
        controller=Controller(NS(log=lambda message:None),self.fusion,self.core)
        self.assertEqual(controller.check_design(self.design),'profiles-rebound')
        self.assertEqual(self.design.computes,1)
        self.assertIs(self.feature.profile,self.ring)
