import math
import unittest
from SketchedGears.timing_pitch import timing_input, pitch_expression
from SketchedGears.belt_geometry import build_belt_from_inputs, build_timing_wheel_from_inputs
from SketchedGears.distance_geometry import distance_from_inputs


class TimingPitchTests(unittest.TestCase):
    def test_pitch_converts_once_and_preserves_expression(self):
        value, source = timing_input('module', .5, 'DrivePitch')
        self.assertAlmostEqual(value, .5/math.pi)
        self.assertEqual(source, '(DrivePitch) / PI')
        self.assertEqual(pitch_expression(source), 'DrivePitch')

    def test_existing_module_expression_displays_equivalent_pitch(self):
        self.assertEqual(pitch_expression('GearModule'), '(GearModule) * PI')
        self.assertEqual(pitch_expression('(A) + (B) / PI'), '((A) + (B) / PI) * PI')
        self.assertEqual(pitch_expression('5 mm / PI'), '(5 mm / PI) * PI')

    def test_other_inputs_are_unchanged(self):
        self.assertEqual(timing_input('teeth', 64, 'BeltTeeth'), (64, 'BeltTeeth'))

    def test_five_mm_pitch_matches_original_geometry(self):
        module, _ = timing_input('module', .5, '5 mm')
        belt = build_belt_from_inputs((64, module, .2, .12))
        wheel = build_timing_wheel_from_inputs((12, .01, module, .2, .12))
        for shape in (belt, wheel):
            self.assertAlmostEqual(shape.values[shape.name('linear_pitch')], .5)
        result = distance_from_inputs((module, 64, 12, 24))
        self.assertAlmostEqual(result.centre*10, 114.60191793000034, places=5)
