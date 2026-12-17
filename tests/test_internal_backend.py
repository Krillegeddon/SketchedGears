"""Exercise the real internal gear creator against the fake API of test_cogwheel_backend.

The internal gear uses the cogwheel's builder, so the same checks apply: every
driving dimension's expression is evaluated through the whole parameter chain
and compared with the drawn geometry. Fusion's solver is checked natively by
fusion_checks/InternalGearSmoke.
"""
import importlib.util
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import test_cogwheel_backend as cogwheel
from test_cogwheel_backend import Constraints, Sketch, fake_api, new_design
from SketchedGears.geometry import FIT_POINTS
from SketchedGears.internal_geometry import build_internal_gear, INTERNAL_INPUT_KEYS, INTERNAL_PROFILE

VALUES = (64, .1, .015, math.radians(20), .005, .2)


class InternalBackendTests(unittest.TestCase):
    assert_dimensions_match_geometry = cogwheel.CogwheelBackendTests.assert_dimensions_match_geometry

    def setUp(self):
        self.storage, modules, fusion_backend = fake_api()
        self.modules = {**modules, 'SketchedGears.fusion_backend': fusion_backend}
        spec = importlib.util.spec_from_file_location('SketchedGears._internal_backend_test',
            Path(__file__).resolve().parents[1]/'SketchedGears'/'internal_backend.py')
        self.backend = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, self.modules):
            spec.loader.exec_module(self.backend)
        self.StepProbe = fusion_backend.StepProbe

    def create(self, values=VALUES, handle_mode='centred', probe=None):
        design = new_design()
        sketch = Sketch(design, handle_mode)
        with patch.dict(sys.modules, self.modules):
            self.backend.create_internal_gear(design, sketch, sketch.anchor, values, {}, 'Ring', probe=probe)
        return design, sketch

    def test_one_tooth_topology_and_metadata(self):
        for mode in ('centred', 'one-sided'):
            design, sketch = self.create(handle_mode=mode)
            pattern = sketch.geometricConstraints.patterns[0]
            self.assertEqual([c.kind for c in pattern.seed],
                             ['arc', 'arc', 'line', 'spline', 'arc', 'spline', 'line', 'arc', 'arc'])
            self.assertIs(pattern.center, sketch.anchor)
            circles = [c for c in sketch.curves if c.kind == 'circle']
            normal = [c for c in circles if not c.isConstruction]
            self.assertEqual(len(normal), 1)  # the outer circle bounds the ring
            shape = build_internal_gear(*VALUES)
            self.assertAlmostEqual(normal[0].radius, shape.values[shape.name('outer_radius')])
            meta = json.loads(sketch.attributes.itemByName('SketchedGears', 'Ring').value)
            self.assertEqual(meta['kind'], 'internal-gear')
            self.assertEqual(meta['profile'], INTERNAL_PROFILE)
            self.assertEqual(meta['tipHandle'], mode)
            self.assertEqual(set(meta['inputs']), set(INTERNAL_INPUT_KEYS))
            self.assertEqual(len(meta['masterTokens']), 9)

    def test_tooth_points_inwards(self):
        design, sketch = self.create()
        seed = sketch.geometricConstraints.patterns[0].seed
        radius = lambda p: math.hypot(p.geometry.x-1, p.geometry.y-2)
        root, tip = seed[0], seed[4]
        self.assertGreater(root.radius, tip.radius)
        self.assertAlmostEqual(min(radius(p) for p in seed[3].fitPoints.items), tip.radius)

    def test_dimension_plan_matches_the_cogwheel(self):
        design, sketch = self.create()
        kinds = [d.kind for d in sketch.dimensions]
        n = len(FIT_POINTS)
        self.assertEqual(kinds.count('vertical'), 1+n+1+1+1+1+2+1)
        self.assertEqual(kinds.count('horizontal'), 1+n+1+1+1+1+2+2)
        self.assertEqual(kinds.count('diameter'), 6+2)  # input carriers + pitch and outer circles
        calls = sketch.geometricConstraints.calls
        count = lambda name: sum(c[0] == name for c in calls)
        self.assertEqual(count('symmetry'), 1+n+2+2)
        self.assertEqual(count('coincident'), 2*2+3)
        for name in ('equal', 'parallel'):
            self.assertEqual(count(name), 0)

    def test_every_dimension_expression_matches_the_drawn_geometry(self):
        for values in (VALUES, (34, .2, .03, math.radians(20), 0, .3),
                       (128, .05, .01, math.radians(14.5), 0, .1), (100, .1, .01, math.radians(25), .01, .2)):
            for mode in ('centred', 'one-sided'):
                with self.subTest(values=values, mode=mode):
                    design, sketch = self.create(values, mode)
                    self.assert_dimensions_match_geometry(sketch, build_internal_gear(*values))
                    for dim in sketch.dimensions:
                        self.assertLess(len(dim.parameter.expression), 10000)

    def test_edited_inputs_drive_the_same_dimensions_as_a_fresh_gear(self):
        design, sketch = self.create()
        before = [c.entityToken for c in sketch.curves]
        for values in ((40, .2, .03, math.radians(20), .01, .3), (128, .05, .01, math.radians(14.5), 0, .1)):
            expressions = dict(teeth=str(values[0]), module=f'{values[1]!r} cm', fillet=f'{values[2]!r} cm',
                               pressure_angle=f'{values[3]!r} rad', backlash=f'{values[4]!r} cm',
                               back_thickness=f'{values[5]!r} cm')
            self.storage.edit_object(design, sketch, 'Ring', expressions)
            _, fresh = self.create(values)
            self.assertEqual(len(sketch.dimensions), len(fresh.dimensions))
            for edited, expected in zip(sketch.dimensions, fresh.dimensions):
                self.assertEqual(edited.kind, expected.kind)
                self.assertAlmostEqual(edited.parameter.value, expected.parameter.value, places=10)
            self.assertEqual(before, [c.entityToken for c in sketch.curves])

    def test_invalid_fillet_adds_no_geometry(self):
        with self.assertRaisesRegex(ValueError, 'Root Fillet Radius is too large'):
            self.create((64, .1, .05, math.radians(20), 0, .2))

    def test_api_errors_name_the_failing_step(self):
        original = Constraints.addSymmetry
        Constraints.addSymmetry = lambda self, a, b, line: (_ for _ in ()).throw(RuntimeError('3 : over constrained'))
        try:
            with self.assertRaisesRegex(RuntimeError, 'Internal Gear — right S symmetric to left: 3 : over'):
                self.create()
        finally:
            Constraints.addSymmetry = original

    def test_step_probe_ends_with_the_outer_circle(self):
        probe = self.StepProbe()
        self.create(probe=probe)
        self.assertEqual(probe.trace[0], 'left spline')
        self.assertEqual(probe.trace[-2:], ['circular pattern', 'outer circle'])


if __name__ == '__main__':
    unittest.main()
