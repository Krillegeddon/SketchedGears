"""Exercise the real Timing Pulley creator against the fake API of test_cogwheel_backend.

As there: the fake places every entity where the creator asks, and each driving
dimension's expression is evaluated through the whole parameter chain and
compared with the drawn geometry. Fusion's solver is checked natively by
fusion_checks/TimingSmoke.
"""
import importlib.util
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from test_cogwheel_backend import Constraints, Sketch, fake_api, new_design
from SketchedGears.pulley_geometry import build_pulley, PULLEY_INPUT_KEYS, PULLEY_PROFILE

M = .5/math.pi
VALUES = (12, .01, M, .2, .12, math.radians(20))


class PulleyBackendTests(unittest.TestCase):
    def setUp(self):
        self.storage, modules, fusion_backend = fake_api()
        self.modules = {**modules, 'SketchedGears.fusion_backend': fusion_backend}
        spec = importlib.util.spec_from_file_location('SketchedGears._pulley_backend_test',
            Path(__file__).resolve().parents[1]/'SketchedGears'/'timing_backend.py')
        self.backend = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, self.modules):
            spec.loader.exec_module(self.backend)
        self.StepProbe = fusion_backend.StepProbe

    def create(self, values=VALUES, expressions=None, probe=None):
        design = new_design()
        sketch = Sketch(design, 'centred')
        with patch.dict(sys.modules, self.modules):
            self.backend.create_timing_wheel(design, sketch, sketch.anchor, values, expressions or {},
                                             'Wheel', probe=probe)
        return design, sketch

    def test_one_tooth_topology_and_metadata(self):
        design, sketch = self.create()
        pattern = sketch.geometricConstraints.patterns[0]
        self.assertEqual([c.kind for c in pattern.seed], ['arc', 'line', 'arc', 'line', 'arc'])
        self.assertIs(pattern.center, sketch.anchor)
        self.assertFalse(any(c.isConstruction for c in pattern.seed))
        construction = [c for c in sketch.curves if c.isConstruction]
        self.assertEqual(sum(c.kind == 'line' for c in construction), 1)  # the centreline
        self.assertEqual({c.kind for c in construction}, {'circle', 'line'})
        self.assertFalse(sketch.handles)
        meta = json.loads(sketch.attributes.itemByName('SketchedGears', 'Wheel').value)
        self.assertEqual(meta['kind'], 'timing-cogwheel')
        self.assertEqual(meta['profile'], PULLEY_PROFILE)
        self.assertEqual(set(meta['inputs']), set(PULLEY_INPUT_KEYS))
        self.assertEqual(len(meta['masterTokens']), 5)

    def test_contour_is_joined_and_mirrored(self):
        design, sketch = self.create()
        parent = {}

        def find(p):
            while parent.get(p, p) is not p:
                p = parent[p]
            return p
        for call in sketch.geometricConstraints.calls:
            if call[0] == 'coincident':
                parent[find(call[1])] = find(call[2])
        seed = sketch.geometricConstraints.patterns[0].seed
        ends = [{find(c.startSketchPoint), find(c.endSketchPoint)} for c in seed]
        for one, two in zip(ends, ends[1:]):
            self.assertEqual(len(one & two), 1)
        for arc in (seed[0], seed[2], seed[4]):
            self.assertIs(find(arc.centerSketchPoint), find(sketch.anchor))
        g_left = (ends[0]-ends[1]).pop().geometry
        g_right = (ends[4]-ends[3]).pop().geometry
        self.assertAlmostEqual(g_left.x-1, -(g_right.x-1))
        self.assertAlmostEqual(g_left.y, g_right.y)
        # G (left) is where the pattern's next tooth ends: angle pi/z left of +Y.
        z = VALUES[0]
        self.assertAlmostEqual(math.atan2(-(g_left.x-1), g_left.y-2), math.pi/z)

    def test_dimension_plan(self):
        design, sketch = self.create()
        kinds = [d.kind for d in sketch.dimensions]
        self.assertEqual(kinds.count('vertical'), 2)  # A, B
        self.assertEqual(kinds.count('horizontal'), 3+2)  # A, B, G; right A', G'
        self.assertEqual(kinds.count('diameter'), 6+1)  # six input carriers + pitch circle
        self.assertEqual(set(kinds), {'vertical', 'horizontal', 'diameter'})
        calls = sketch.geometricConstraints.calls
        count = lambda name: sum(c[0] == name for c in calls)
        self.assertEqual(count('symmetry'), 1)  # B'
        self.assertEqual(count('vertical'), 1)  # centreline
        self.assertEqual(count('on-curve'), 1)  # K on the land arc
        # Per half: floor arc centre + floor arc to B; land arc centre + both ends.
        self.assertEqual(count('coincident'), 2*2+3)
        for name in ('equal', 'parallel'):
            self.assertEqual(count(name), 0)
        names = {d.parameter.name for d in sketch.dimensions}
        reused = [d for d in sketch.dimensions if d.parameter.expression in names]
        self.assertEqual(len(reused), 2)  # A' and G'

    def test_every_dimension_expression_matches_the_drawn_geometry(self):
        for values in (VALUES, (8, 0, M, .1, .06, 0), (60, .02, .3/math.pi, .15, .09, math.radians(30)),
                       (512, .01, M, .2, .12, math.radians(20))):
            with self.subTest(values=values):
                design, sketch = self.create(values)
                for dim in sketch.dimensions:
                    self.assertAlmostEqual(dim.parameter.value, dim.measured, places=10,
                                           msg=f'{dim.kind} {dim.parameter.expression[:80]}')
                    self.assertLess(len(dim.parameter.expression), 2000)

    def test_points_are_the_pulley_corners(self):
        design, sketch = self.create()
        shape = build_pulley(*VALUES)
        seed = sketch.geometricConstraints.patterns[0].seed
        for line, side in ((seed[1], -1), (seed[3], 1)):
            for point, key in ((line.startSketchPoint, 'B'), (line.endSketchPoint, 'A')):
                x, y = shape.position(key, side)
                self.assertAlmostEqual(point.geometry.x, 1+x)
                self.assertAlmostEqual(point.geometry.y, 2+y)

    def test_edited_inputs_drive_the_same_dimensions_as_a_fresh_pulley(self):
        design, sketch = self.create()
        before = [c.entityToken for c in sketch.curves]
        for values in ((24, .02, .3/math.pi, .15, .09, math.radians(15)), (200, 0, M, .2, .12, 0)):
            expressions = dict(teeth=str(values[0]), clearance=f'{values[1]!r} cm', module=f'{values[2]!r} cm',
                               thickness=f'{values[3]!r} cm', tooth_height=f'{values[4]!r} cm',
                               flank_angle=f'{values[5]!r} rad')
            self.storage.edit_object(design, sketch, 'Wheel', expressions)
            _, fresh = self.create(values)
            self.assertEqual(len(sketch.dimensions), len(fresh.dimensions))
            for edited, expected in zip(sketch.dimensions, fresh.dimensions):
                self.assertEqual(edited.kind, expected.kind)
                self.assertAlmostEqual(edited.parameter.value, expected.parameter.value, places=10)
            self.assertEqual(before, [c.entityToken for c in sketch.curves])

    def test_shared_expression_is_kept(self):
        design, sketch = self.create(expressions={'module': '(DrivePitch) / PI'})
        meta = json.loads(sketch.attributes.itemByName('SketchedGears', 'Wheel').value)
        self.assertEqual(meta['inputRecords']['module']['expression'], '(DrivePitch) / PI')

    def test_invalid_clearance_adds_no_geometry(self):
        with self.assertRaisesRegex(ValueError, 'Clearance leaves no material'):
            self.create((12, .2, M, .2, .12, 0))

    def test_step_probe_names_every_step(self):
        probe = self.StepProbe()
        self.create(probe=probe)
        self.assertEqual(probe.trace[0], 'left flank line')
        self.assertEqual(probe.trace[-1], 'circular pattern')
        self.assertEqual(len(probe.trace), len(set(probe.trace)))

    def test_api_errors_name_the_failing_step(self):
        original = Constraints.addSymmetry
        Constraints.addSymmetry = lambda self, a, b, line: (_ for _ in ()).throw(RuntimeError('3 : over constrained'))
        try:
            with self.assertRaisesRegex(RuntimeError, 'Timing Pulley — right B symmetric to left: 3 : over'):
                self.create()
        finally:
            Constraints.addSymmetry = original


if __name__ == '__main__':
    unittest.main()
