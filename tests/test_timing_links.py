"""Standalone timing pulleys own every input and need no belt definition."""
import json
import unittest
from test_sketch_storage import FakeDesign,FakeSketch,load_storage
from SketchedGears.belt_geometry import build_belt,BELT_INPUT_KEYS
from SketchedGears.pulley_geometry import build_pulley,PULLEY_INPUT_KEYS,PULLEY_PROFILE


class TimingLinksTests(unittest.TestCase):
    """Also the storage fixture of the distance and length tests."""

    def setUp(self):
        self.store=load_storage();self.design=FakeDesign()
        self.source=FakeSketch(self.design);self.target=FakeSketch(self.design)

    def add_wheel(self):
        w=build_pulley(12,.01,.2,.2,.12,prefix='Wheel')
        _,records=self.store.create_sketch_inputs(self.design,self.target,self.target.anchor,w,{},PULLEY_INPUT_KEYS)
        metadata=self.store.attach_storage(dict(name='Wheel',prefix='Wheel',kind='timing-cogwheel',
                                                profile=PULLEY_PROFILE),records,self.target.anchor)
        self.target.attributes.add('SketchedGears','Wheel',json.dumps(metadata))
        return metadata

    def test_edit_all_wheel_inputs_without_source_or_callbacks(self):
        self.add_wheel()
        metadata=self.store.edit_object(self.design,self.target,'Wheel',dict(
            teeth='24',clearance='0.2 mm',module='1.5 mm',thickness='1.5 mm',tooth_height='0.9 mm',
            flank_angle='15 deg'))
        values,_=self.store.read_inputs(self.design,self.target,metadata)
        shape=self.store.build_edited_shape(self.design,self.target,metadata,values)
        self.assertAlmostEqual(shape.values[shape.name('pitch')],3.6)
        self.assertNotIn('beltReference',metadata)
        self.assertEqual(set(values),set(PULLEY_INPUT_KEYS))

    def test_belt_edit_does_not_change_wheel_parameters(self):
        self.add_wheel()
        b=build_belt(64,.2,.2,.12,prefix='Belt')
        _,records=self.store.create_sketch_inputs(self.design,self.source,self.source.anchor,b,{},BELT_INPUT_KEYS)
        metadata=self.store.attach_storage(dict(name='Belt',prefix='Belt',kind='timing-belt'),records,self.source.anchor)
        self.source.attributes.add('SketchedGears','Belt',json.dumps(metadata))
        before=[d.parameter.expression for d in self.target.dimensions]
        self.store.edit_object(self.design,self.source,'Belt',dict(teeth='80',module='1.5 mm',thickness='1.5 mm',tooth_height='0.9 mm'))
        self.assertEqual(before,[d.parameter.expression for d in self.target.dimensions])
