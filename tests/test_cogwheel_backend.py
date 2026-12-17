"""Exercise the real cogwheel creator against a fake API boundary, not a Fusion solver.

The fake places every entity where the creator asks. Each driving dimension's
expression is then evaluated through the whole parameter chain and compared with
the geometry: this catches wrong expressions, wrong signs and broken reuse of the
left flank's dimensions by the right flank. It cannot prove Fusion's solver
accepts the constraint set; fusion_checks/SketchedGearsSmoke does that natively.
"""
import importlib.util
import json
import math
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import patch

from test_local_parameters import calculate
from test_sketch_storage import Attributes, FakeDesign, FakeSketch, load_storage
from test_belt_arc_backend import Parameter
from SketchedGears.geometry import build_tooth, PROFILE, BACKLASH_CONVENTION, FIT_POINTS, HANDLE_ENDS


class P3:
    def __init__(self, x, y, z=0):
        self.x, self.y, self.z = x, y, z

    def distanceTo(self, other):
        return math.hypot(self.x-other.x, self.y-other.y)


class Point:
    def __init__(self, sketch, position):
        self.parentSketch = sketch
        self.geometry = P3(position.x, position.y)
        self.attributes = Attributes()
        self.isValid = True
        self.isFixed = False
        self.isFullyConstrained = False
        self.geometricConstraints = []
        self.entityToken = 'point'+str(len(sketch.points))
        sketch.points.append(self)
        sketch.design.entities[self.entityToken] = [self]


class Curve(NS):
    pass


class Spline(Curve):
    def activateTangentHandle(self, point):
        sketch = self.parentSketch
        fits = self.fitPoints.items
        index = fits.index(point)
        neighbour = fits[1] if index == 0 else fits[-2]
        q = point.geometry
        dx, dy = q.x-neighbour.geometry.x, q.y-neighbour.geometry.y
        length = math.hypot(dx, dy)
        dx, dy = dx/length*.05, dy/length*.05  # outward at Q, inward at S
        if sketch.handle_mode == 'centred':
            a = Point(sketch, P3(q.x-dx, q.y-dy))
            b = Point(sketch, P3(q.x+dx, q.y+dy))
        else:
            a, b = point, Point(sketch, P3(q.x+dx, q.y+dy))
        handle = sketch.curve('handle', a, b)
        handle.isConstruction = True
        handle.length = a.geometry.distanceTo(b.geometry)
        sketch.handles.append((point, handle))
        return handle


class Curves:
    def __init__(self, sketch):
        self.sketch = sketch

    def point(self, value):
        return value if isinstance(value, Point) else Point(self.sketch, value)

    def addByTwoPoints(self, a, b):
        return self.sketch.curve('line', self.point(a), self.point(b))

    def addByCenterRadius(self, center, radius):
        return self.sketch.curve('circle', center=center, radius=radius)

    def addByCenterStartSweep(self, center, start, sweep):
        if isinstance(center, Point) and center is self.sketch.anchor:
            raise AssertionError('Arcs must not reuse the selected centre point (origin over-constraint).')
        center = self.point(center)
        start = self.point(start)
        o, p = center.geometry, start.geometry
        x, y = p.x-o.x, p.y-o.y
        end = Point(self.sketch, P3(o.x+x*math.cos(sweep)-y*math.sin(sweep),
                                    o.y+x*math.sin(sweep)+y*math.cos(sweep)))
        return self.sketch.curve('arc', start, end, center, math.hypot(x, y))

    def addByThreePoints(self, start, middle, end):
        # Like Fusion, create fresh end points (and swap them) so the creator has
        # to join the contour itself.
        (ax, ay), (bx, by), (cx, cy) = ((p.geometry.x, p.geometry.y) if isinstance(p, Point)
                                        else (p.x, p.y) for p in (start, middle, end))
        d = 2*(ax*(by-cy)+bx*(cy-ay)+cx*(ay-by))
        ux = ((ax*ax+ay*ay)*(by-cy)+(bx*bx+by*by)*(cy-ay)+(cx*cx+cy*cy)*(ay-by))/d
        uy = ((ax*ax+ay*ay)*(cx-bx)+(bx*bx+by*by)*(ax-cx)+(cx*cx+cy*cy)*(bx-ax))/d
        centre = Point(self.sketch, P3(ux, uy))
        return self.sketch.curve('arc', Point(self.sketch, P3(cx, cy)), Point(self.sketch, P3(ax, ay)),
                                 centre, math.hypot(ax-ux, ay-uy))

    def add(self, collection):
        fits = [Point(self.sketch, p) for p in collection.items]
        spline = self.sketch.curve('spline', fits[0], fits[-1], cls=Spline)
        spline.fitPoints = NS(items=fits, count=len(fits), item=lambda i: fits[i])
        return spline


class Dimensions:
    def __init__(self, sketch):
        self.sketch = sketch

    def add(self, kind, entities, value):
        dim = NS(kind=kind, entities=entities, parameter=Parameter(self.sketch.design, value),
                 measured=value, parentSketch=self.sketch, isValid=True,
                 entityToken='dim'+str(len(self.sketch.dimensions)))
        self.sketch.dimensions.append(dim)
        self.sketch.design.entities[dim.entityToken] = [dim]
        return dim

    def addDiameterDimension(self, circle, position):
        return self.add('diameter', (circle,), 2*circle.radius)

    def addRadialDimension(self, arc, position):
        return self.add('radius', (arc,), arc.radius)

    def addDistanceDimension(self, a, b, orientation, position):
        dx, dy = b.geometry.x-a.geometry.x, b.geometry.y-a.geometry.y
        value = {'horizontal': abs(dx), 'vertical': abs(dy), 'aligned': math.hypot(dx, dy)}[orientation]
        return self.add(orientation, (a, b), value)


class Constraints:
    def __init__(self, sketch):
        self.sketch = sketch
        self.calls = []
        self.patterns = []

    def addCoincident(self, a, b):
        if not isinstance(b, Point):
            # Point on curve: only arcs are used (centreline end K on the tip arc).
            o = b.centerSketchPoint.geometry
            if abs(a.geometry.distanceTo(o)-b.radius) > 1e-9:
                raise AssertionError('Point must already lie on the arc.')
            self.calls.append(('on-curve', a, b))
            return NS(kind='on-curve')
        if a.geometry.distanceTo(b.geometry) > 1e-9:
            raise AssertionError('Coincident points must already coincide.')
        constraint = NS(kind='coincident', point=a, entity=b)
        for p in (a, b):
            if any(c.entity in (a, b) and c.point in (a, b) for c in p.geometricConstraints):
                raise AssertionError('Duplicate coincident constraint: over-constrained.')
        a.geometricConstraints.append(constraint)
        b.geometricConstraints.append(constraint)
        self.calls.append(('coincident', a, b))
        return constraint

    def addSymmetry(self, a, b, line):
        o = line.startSketchPoint.geometry
        if abs((a.geometry.x-o.x)+(b.geometry.x-o.x)) > 1e-9 or abs(a.geometry.y-b.geometry.y) > 1e-9:
            raise AssertionError('Symmetric points must already be mirror images.')
        self.calls.append(('symmetry', a, b, line))
        return object()

    def addEqual(self, a, b):
        self.calls.append(('equal', a, b))
        return object()

    def addVertical(self, line):
        if abs(line.startSketchPoint.geometry.x-line.endSketchPoint.geometry.x) > 1e-9:
            raise AssertionError('The centreline must already be vertical.')
        self.calls.append(('vertical', line))
        return object()

    def addParallel(self, a, b):
        self.calls.append(('parallel', a, b))
        return object()

    def createCircularPatternInput(self, seed, center):
        return NS(seed=seed, center=center)

    def addCircularPattern(self, pattern):
        self.patterns.append(pattern)
        return object()


class Sketch(FakeSketch):
    def __init__(self, design, handle_mode):
        super().__init__(design)
        self.points, self.curves, self.handles = [], [], []
        self.handle_mode = handle_mode
        self.anchor = Point(self, P3(1, 2))
        collection = Curves(self)
        self.sketchCurves = NS(sketchLines=collection, sketchArcs=collection, sketchCircles=collection,
                               sketchFittedSplines=collection)
        self.sketchDimensions = Dimensions(self)
        self.geometricConstraints = Constraints(self)
        self.sketchPoints = NS(add=lambda p: Point(self, p))

    def curve(self, kind, a=None, b=None, center=None, radius=None, cls=Curve):
        c = cls(kind=kind, startSketchPoint=a, endSketchPoint=b, centerSketchPoint=center,
                radius=radius, isConstruction=False, attributes=Attributes(),
                parentSketch=self, isValid=True, entityToken='curve'+str(len(self.curves)))
        self.design.entities[c.entityToken] = [c]
        self.curves.append(c)
        return c


def fake_api():
    """Fake adsk modules plus a fusion_backend module loaded against them."""
    storage = load_storage()
    adsk, core, fusion = (ModuleType(n) for n in ('adsk', 'adsk.core', 'adsk.fusion'))
    adsk.core, adsk.fusion = core, fusion
    core.Point3D = NS(create=lambda x, y, z: P3(x, y, z))
    core.ValueInput = NS(createByString=lambda s: s)

    def collection():
        items = []
        return NS(items=items, add=items.append)
    core.ObjectCollection = NS(create=collection)
    fusion.DesignTypes = NS(ParametricDesignType='parametric')
    fusion.CoincidentConstraint = NS(cast=lambda c: c if getattr(c, 'kind', None) == 'coincident' else None)
    fusion.DimensionOrientations = NS(AlignedDimensionOrientation='aligned',
                                      HorizontalDimensionOrientation='horizontal',
                                      VerticalDimensionOrientation='vertical')
    modules = {'adsk': adsk, 'adsk.core': core, 'adsk.fusion': fusion,
               'SketchedGears.sketch_storage': storage}
    spec = importlib.util.spec_from_file_location('SketchedGears._cogwheel_backend_test',
        Path(__file__).resolve().parents[1]/'SketchedGears'/'fusion_backend.py')
    backend = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(backend)
    return storage, modules, backend


def new_design():
    design = FakeDesign()
    design.designType = 'parametric'
    design.allParameters = []
    design.parameters = []
    design.shared = {}
    return design


class CogwheelBackendTests(unittest.TestCase):
    def setUp(self):
        self.storage, self.modules, self.backend = fake_api()

    def create(self, values, handle_mode='centred', probe=None):
        design = new_design()
        sketch = Sketch(design, handle_mode)
        with patch.dict(sys.modules, self.modules):
            self.backend.create_gear(design, sketch, sketch.anchor, values, {}, 'Gear', probe=probe)
        return design, sketch

    def assert_dimensions_match_geometry(self, sketch, tooth):
        # Free handle ends: the fake draws handles at a fixed size, so compare with
        # the candidate the creator must have chosen instead of the drawing.
        free_ends = {}
        for fit, handle in sketch.handles:
            key = min(('S', 'Q'), key=lambda k: math.dist((abs(fit.geometry.x-1), fit.geometry.y-2),
                                                          tooth.xy(tooth.left[k])))
            if sketch.handle_mode == 'centred':
                direction, scale = {'S': ('out', .5), 'Q': ('in', .5)}[key]
            else:  # the fake's one-sided handles point away from the neighbouring fit point
                direction, scale = {'S': ('in', 1.0), 'Q': ('out', 1.0)}[key]
            for point in (handle.startSketchPoint, handle.endSketchPoint):
                if point is not fit:
                    free_ends[id(point)] = key + HANDLE_ENDS[(direction, scale)]
        checked = handles = 0
        for dim in sketch.dimensions:
            value = dim.parameter.value
            self.assertNotEqual(dim.kind, 'aligned')
            if dim.kind in ('horizontal', 'vertical') and id(dim.entities[1]) in free_ends:
                handles += 1
                x, y = tooth.xy(tooth.left[free_ends[id(dim.entities[1])]])
                self.assertAlmostEqual(value, abs(x if dim.kind == 'horizontal' else y), places=10)
            else:
                checked += 1
                self.assertAlmostEqual(value, dim.measured, places=10,
                                       msg=f'{dim.kind} {dim.parameter.expression[:80]}')
        self.assertEqual(handles, 4)  # left S and Q handle ends, x and y
        self.assertGreater(checked, 15)

    def test_one_tooth_topology_and_metadata(self):
        for mode in ('centred', 'one-sided'):
            design, sketch = self.create((24, .1, .015, math.radians(20), .005), mode)
            pattern = sketch.geometricConstraints.patterns[0]
            self.assertEqual([c.kind for c in pattern.seed],
                             ['arc', 'arc', 'line', 'spline', 'arc', 'spline', 'line', 'arc', 'arc'])
            self.assertIs(pattern.center, sketch.anchor)
            self.assertFalse(any(c.isConstruction for c in pattern.seed))
            self.assertEqual(len(sketch.handles), 4)
            # Construction: the spline handles, the pitch/input circles and one centreline.
            construction = [c for c in sketch.curves if c.isConstruction]
            self.assertEqual(sum(c.kind == 'handle' for c in construction), 4)
            self.assertEqual(sum(c.kind == 'line' for c in construction), 1)
            self.assertEqual({c.kind for c in construction}, {'handle', 'circle', 'line'})
            meta = json.loads(sketch.attributes.itemByName('SketchedGears', 'Gear').value)
            self.assertEqual(meta['profile'], PROFILE)
            self.assertEqual(meta['backlashConvention'], BACKLASH_CONVENTION)
            self.assertEqual(meta['tipHandle'], mode)
            self.assertEqual(len(meta['masterTokens']), 9)

    def test_contour_is_joined_end_to_end(self):
        design, sketch = self.create((24, .1, .015, math.radians(20), 0))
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
        for arc in (seed[0], seed[4], seed[8]):
            self.assertIs(find(arc.centerSketchPoint), find(sketch.anchor))
        # The open tooth starts at X and ends at X' (closed by the pattern).
        x_left = (ends[0]-ends[1]).pop().geometry
        x_right = (ends[8]-ends[7]).pop().geometry
        self.assertAlmostEqual(x_left.x-1, -(x_right.x-1))
        self.assertAlmostEqual(x_left.y, x_right.y)

    def test_dimension_plan(self):
        design, sketch = self.create((24, .1, .015, math.radians(20), 0))
        kinds = [d.kind for d in sketch.dimensions]
        n = len(FIT_POINTS)
        # Left: S, fit points, Q, R, L and both handle ends; nothing on the right.
        self.assertEqual(kinds.count('vertical'), 1+n+1+1+1+2)
        # Left: S, fit points, Q, R, L, F, X and both handle ends; right: F', X' and Q'.
        self.assertEqual(kinds.count('horizontal'), 1+n+1+1+1+1+1+2+3)
        self.assertEqual(kinds.count('diameter'), 5+1)  # five input carriers + pitch circle
        self.assertEqual(set(kinds), {'vertical', 'horizontal', 'diameter'})
        calls = sketch.geometricConstraints.calls
        count = lambda name: sum(c[0] == name for c in calls)
        self.assertEqual(count('symmetry'), 1+n+2+2)  # S, fit points, F, R, both handle ends
        self.assertEqual(count('vertical'), 1)
        self.assertEqual(count('on-curve'), 1)  # K on the tip arc
        # No constraint with two solutions (they flipped on parameter changes).
        for name in ('equal', 'parallel'):
            self.assertEqual(count(name), 0)

    def test_every_dimension_expression_matches_the_drawn_geometry(self):
        for values in ((24, .1, .015, math.radians(20), 0), (8, .2, .02, math.radians(14.5), .01),
                       (60, .1, .038, math.radians(20), .005), (128, .05, .006, math.radians(25), 0)):
            for mode in ('centred', 'one-sided'):
                with self.subTest(values=values, mode=mode):
                    design, sketch = self.create(values, mode)
                    tooth = build_tooth(*values[:3], pressure_angle=values[3], backlash=values[4])
                    self.assert_dimensions_match_geometry(sketch, tooth)

    def test_right_flank_reuses_left_flank_dimensions(self):
        design, sketch = self.create((24, .1, .015, math.radians(20), 0))
        names = {d.parameter.name for d in sketch.dimensions}
        reused = [d for d in sketch.dimensions if d.parameter.expression in names]
        self.assertEqual(len(reused), 3)  # F', X' and Q'
        for dim in sketch.dimensions:
            self.assertLess(len(dim.parameter.expression), 10000)

    def test_edited_inputs_drive_the_same_dimensions_as_a_fresh_gear(self):
        design, sketch = self.create((24, .1, .015, math.radians(20), 0))
        before = [c.entityToken for c in sketch.curves]
        for values in ((40, .2, .03, math.radians(25), .01), (60, .1, .038, math.radians(20), .005),
                       (8, .1, .004, math.radians(14.5), 0)):
            expressions = dict(teeth=str(values[0]), module=f'{values[1]!r} cm', fillet=f'{values[2]!r} cm',
                               pressure_angle=f'{values[3]!r} rad', backlash=f'{values[4]!r} cm')
            self.storage.edit_object(design, sketch, 'Gear', expressions)
            _, fresh = self.create(values)
            self.assertEqual(len(sketch.dimensions), len(fresh.dimensions))
            for edited, expected in zip(sketch.dimensions, fresh.dimensions):
                self.assertEqual(edited.kind, expected.kind)
                self.assertAlmostEqual(edited.parameter.value, expected.parameter.value, places=10)
            self.assertEqual(before, [c.entityToken for c in sketch.curves])

    def test_edit_pins_the_free_centre_while_fusion_resolves(self):
        design, sketch = self.create((24, .1, .015, math.radians(20), 0))
        modify, states = design.modifyParameters, []

        def recording(parameters, values):
            states.append(sketch.anchor.isFixed)
            return modify(parameters, values)
        design.modifyParameters = recording
        expressions = dict(teeth='12', module='0.1 cm', fillet='0.015 cm', pressure_angle='20 deg', backlash='0 cm')
        with patch.dict(sys.modules, self.modules):
            self.storage.edit_object(design, sketch, 'Gear', expressions)
        self.assertEqual(states, [True])
        self.assertFalse(sketch.anchor.isFixed)

    def test_invalid_fillet_adds_no_geometry(self):
        with self.assertRaisesRegex(ValueError, 'Root Fillet Radius is too large'):
            self.create((40, .1, .038, math.radians(25), 0))

    def test_spline_points_are_the_involute_points(self):
        values = (24, .1, .015, math.radians(20), .005)
        design, sketch = self.create(values)
        tooth = build_tooth(*values[:3], pressure_angle=values[3], backlash=values[4])
        splines = [c for c in sketch.curves if c.kind == 'spline']
        for spline, side in zip(splines, (-1, 1)):
            self.assertEqual(len(spline.fitPoints.items), len(FIT_POINTS)+2)
            for point, key in zip(spline.fitPoints.items, ('S', *FIT_POINTS, 'Q')):
                x, y = tooth.position(key, side)
                self.assertAlmostEqual(point.geometry.x, 1+x)
                self.assertAlmostEqual(point.geometry.y, 2+y)


    def test_every_joint_has_exactly_one_coincident(self):
        design, sketch = self.create((24, .1, .015, math.radians(20), 0))
        pairs = [frozenset((id(c[1]), id(c[2]))) for c in sketch.geometricConstraints.calls
                 if c[0] == 'coincident']
        self.assertEqual(len(pairs), len(set(pairs)))
        # Arcs are created from coordinates: per flank root arc to R + root centre;
        # tip arc 2 ends + centre. The fillet arc's own ends are R and L.
        self.assertEqual(len(pairs), 2*2+3)
        symmetric = [c for c in sketch.geometricConstraints.calls if c[0] == 'symmetry']
        line = symmetric[0][3]
        self.assertTrue(line.isConstruction)
        self.assertIs(line.startSketchPoint, sketch.anchor)

    def test_step_probe_stops_and_names_every_step(self):
        values = (24, .1, .015, math.radians(20), 0)
        full = self.backend.StepProbe()
        self.create(values, probe=full)
        self.assertEqual(full.trace[0], 'left spline')
        self.assertEqual(full.trace[-1], 'circular pattern')
        self.assertEqual(len(full.trace), len(set(full.trace)))
        for limit in (1, 10, len(full.trace)//2):
            probe = self.backend.StepProbe(limit)
            with self.assertRaises(self.backend.ProbeStop) as stopped:
                self.create(values, probe=probe)
            self.assertEqual(probe.trace, full.trace[:limit])
            self.assertEqual(str(stopped.exception), full.trace[limit])

    def test_api_errors_name_the_failing_step(self):
        original = Constraints.addSymmetry
        Constraints.addSymmetry = lambda self, a, b, line: (_ for _ in ()).throw(RuntimeError('3 : over constrained'))
        try:
            with self.assertRaisesRegex(RuntimeError, 'Cogwheel — right S symmetric to left: 3 : over'):
                self.create((24, .1, .015, math.radians(20), 0))
        finally:
            Constraints.addSymmetry = original

    def test_free_centre_is_pinned_during_the_build_only(self):
        states = []
        original = Constraints.addCoincident

        def recording(constraints, one, two):
            states.append(constraints.sketch.anchor.isFixed)
            return original(constraints, one, two)
        Constraints.addCoincident = recording
        try:
            probe = self.backend.StepProbe()
            design, sketch = self.create((12, .05, .001, math.radians(20), .001), probe=probe)
        finally:
            Constraints.addCoincident = original
        self.assertTrue(states and all(states))
        self.assertFalse(sketch.anchor.isFixed)
        trace = probe.trace
        # Right handles only after the tip arc has closed Q'.
        self.assertLess(trace.index('tip arc to left Q'), trace.index('right handle at S'))
        self.assertLess(trace.index('left handle at Q'), trace.index('right root arc'))

    def test_fixed_or_constrained_centre_is_left_alone(self):
        for fixed, constrained in ((True, False), (False, True)):
            point = NS(isFixed=fixed, isFullyConstrained=constrained)
            with self.backend.pinned(point):
                self.assertEqual(point.isFixed, fixed)
            self.assertEqual(point.isFixed, fixed)

    def test_diagnosis_rebuilds_in_temporary_sketches_and_writes_a_report(self):
        spec = importlib.util.spec_from_file_location('SketchedGears.cogwheel_diagnostics',
            Path(__file__).resolve().parents[1]/'SketchedGears'/'cogwheel_diagnostics.py')
        diagnostics = importlib.util.module_from_spec(spec)
        modules = {**self.modules, 'SketchedGears.fusion_backend': self.backend}
        self.modules['adsk.core'].Application = NS(get=lambda: NS(log=lambda text: None))
        design = new_design()
        temporary = []

        def add_sketch(plane):
            sketch = Sketch(design, 'centred')
            sketch.deleteMe = lambda: temporary.remove(sketch)
            temporary.append(sketch)
            return sketch
        sketch = Sketch(design, 'centred')
        sketch.parentComponent = NS(sketches=NS(add=add_sketch), xYConstructionPlane='xy')
        values = (24, .1, .015, math.radians(20), 0)
        original = Constraints.addCoincident
        calls = []

        def failing(constraints, one, two):
            calls.append(1)
            if len(calls) == 6:  # fail once, in the first (undeferred) rebuild
                raise RuntimeError('3 : failed to solve')
            return original(constraints, one, two)
        Constraints.addCoincident = failing
        try:
            with patch.dict(sys.modules, modules):
                spec.loader.exec_module(diagnostics)
                with patch.object(diagnostics.tempfile, 'gettempdir', return_value=self.tmp()):
                    summary, path = diagnostics.diagnose(
                        design, sketch, values, RuntimeError('Cogwheel — tip arc to left Q: 3 : failed'))
        finally:
            Constraints.addCoincident = original
        self.assertEqual(temporary, [])  # every temporary sketch deleted
        report = json.loads(path.read_text())
        self.assertNotIn('diagnosis error', report)
        self.assertIn('fails at', summary[0])
        self.assertIn('2 undeferred, stopped before failing step', report)
        stopped = report['3 deferred, stopped before reported step']
        self.assertEqual(stopped['stopped_before'], 'tip arc to left Q')
        self.assertEqual(stopped['dimension mismatches'], [])
        self.assertIsInstance(stopped['entities'], dict, stopped['entities'])
        self.assertLess(stopped['entities']['left Q']['error_mm'], 1e-9)
        self.assertGreater(len(stopped['dimensions']), 20)

    def tmp(self):
        import tempfile
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return directory.name


if __name__ == '__main__':
    unittest.main()
