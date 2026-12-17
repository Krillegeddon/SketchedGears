"""Timing Pulley tooth: three points per half tooth, matching the arc Timing Belt."""
import math
import unittest

from SketchedGears.belt_arc_geometry import build_arc_belt
from SketchedGears.geometry import InlineExpressions
from SketchedGears.pulley_geometry import (build_pulley, build_pulley_from_inputs, pulley_outline,
                                           pulley_area, PULLEY_INPUT_KEYS, DEFAULT_FLANK_ANGLE)
from test_geometry import intersects
from test_inline_expressions import evaluate

P = .5  # 5 mm pitch
M = P/math.pi


def value(g, key):
    return g.values[g.name(key)]


def contour_radius(g, theta):
    """Exact pulley contour radius at polar angle theta from +Y (either side)."""
    z = value(g, 'teeth')
    rl, rg = value(g, 'land_radius'), value(g, 'groove_radius')
    a_land, a_floor = value(g, 'land_angle'), value(g, 'floor_angle')
    theta = abs(math.remainder(theta, 2*math.pi/z))
    if theta <= a_land-1e-12:
        return rl
    if theta >= a_floor-1e-12:  # includes a radial flank (flank angle 0): its groove side
        return rg
    a = (rl*math.sin(a_land), rl*math.cos(a_land))
    b = (rg*math.sin(a_floor), rg*math.cos(a_floor))
    u = (math.sin(theta), math.cos(theta))
    d = (b[0]-a[0], b[1]-a[1])
    return (a[0]*d[1]-a[1]*d[0])/(u[0]*d[1]-u[1]*d[0])


def bent_belt(belt, z, samples=60):
    """The belt's inner contour (one period) bent onto a pulley with z teeth."""
    R = value(belt, 'rp')
    r = M*z/2
    corners = [belt.xy(p) for p in belt.points]
    points = []
    for (ax, ay), (bx, by) in zip(corners, corners[1:]):
        for i in range(samples+1):
            # Arcs are concentric, so sampling by angle/radius is exact for them;
            # flanks are straight lines in the printed belt.
            t = i/samples
            if math.isclose(math.hypot(ax, ay), math.hypot(bx, by)):
                radius = math.hypot(ax, ay)
                angle = math.atan2(ay, ax)+t*math.remainder(math.atan2(by, bx)-math.atan2(ay, ax), 2*math.pi)
                x, y = radius*math.cos(angle), radius*math.sin(angle)
            else:
                x, y = ax+(bx-ax)*t, ay+(by-ay)*t
            arc = (math.atan2(y, x)-math.pi/2)*R  # along the midline from corner0
            depth = R-math.hypot(x, y)
            points.append((arc, depth))
    # Belt tooth centre (middle of corner1..corner4) to the pulley's groove centre.
    centre = 1.5*math.pi/value(belt, 'teeth')*R
    return [((arc-centre)/r+math.pi/z, r-depth) for arc, depth in points]  # (angle from +Y, radius)


class PulleyGeometryTests(unittest.TestCase):
    def test_radii_and_corner_angles(self):
        for z, c, t, h, phi in ((12, .01, .2, .12, math.radians(20)), (8, 0, .1, .06, 0),
                                (200, .02, .2, .15, math.radians(30))):
            g = build_pulley(z, c, M, t, h, phi)
            rp = M*z/2
            self.assertAlmostEqual(value(g, 'rp'), rp)
            self.assertAlmostEqual(value(g, 'pitch'), 2*rp)
            self.assertAlmostEqual(value(g, 'land_radius'), rp-t/2-c)
            self.assertAlmostEqual(value(g, 'groove_radius'), rp-t/2-c-h)
            # Groove half-widths along the pitch line: p/4 + c at the land and
            # p/4 - h*tan(phi) + c at the floor (straight belt tooth, widened by c).
            groove = math.pi/z
            self.assertAlmostEqual((groove-value(g, 'land_angle'))*rp, P/4+c, places=12)
            self.assertAlmostEqual((groove-value(g, 'floor_angle'))*rp, P/4-h*math.tan(phi)+c, places=12)
            for key, radius, angle in (('A', value(g, 'land_radius'), value(g, 'land_angle')),
                                       ('B', value(g, 'groove_radius'), value(g, 'floor_angle')),
                                       ('G', value(g, 'groove_radius'), groove)):
                x, y = g.position(key, -1)
                self.assertAlmostEqual(x, -radius*math.sin(angle), places=12)
                self.assertAlmostEqual(y, radius*math.cos(angle), places=12)
            self.assertEqual([p.name for p in g.parameters[:6]], [g.name(k) for k in PULLEY_INPUT_KEYS])

    def test_zero_clearance_pulley_holds_the_bent_belt_without_overlap(self):
        # Any belt of the same pitch, thickness, tooth height and flank angle,
        # printed with any tooth count, wraps around any pulley: belt material
        # (outside its inner contour) never enters pulley material.
        for phi in (0, math.radians(10), math.radians(20), math.radians(30)):
            for N in (20, 40, 64, 120, 300, 512):
                try:
                    belt = build_arc_belt(N, M, .2, .12, phi)
                except ValueError:
                    continue
                for z in (8, 12, 24, 60, 200):
                    with self.subTest(phi=phi, N=N, z=z):
                        g = build_pulley(z, 0, M, .2, .12, phi)
                        for angle, radius in bent_belt(belt, z):
                            self.assertLessEqual(contour_radius(g, angle), radius+1e-12)

    def test_zero_clearance_lands_and_tooth_roots_touch_the_belt(self):
        belt = build_arc_belt(64, M, .2, .12, math.radians(20))
        g = build_pulley(12, 0, M, .2, .12, math.radians(20))
        touching = sum(abs(contour_radius(g, a)-r) < 1e-12 for a, r in bent_belt(belt, 12))
        self.assertGreater(touching, 100)  # the whole land arc plus the root corners

    def test_clearance_opens_the_grooves_without_changing_pitch(self):
        for z in (12, 200):
            zero = build_pulley(z, 0, M, .2, .12)
            open_ = build_pulley(z, .01, M, .2, .12)
            self.assertEqual(value(zero, 'pitch'), value(open_, 'pitch'))
            for i in range(401):
                theta = 2*math.pi/z*i/400
                self.assertLess(contour_radius(open_, theta), contour_radius(zero, theta)+1e-12)

    def test_pattern_closes_without_crossings(self):
        for z in (8, 12, 24, 200, 512):
            g = build_pulley(z, .01, M, .2, .12)
            seed = pulley_outline(g)

            def rotate(p, a):
                x, y = p
                return x*math.cos(a)-y*math.sin(a), x*math.sin(a)+y*math.cos(a)
            # The pattern turns counter-clockwise: G' of one tooth becomes G of the next.
            self.assertLess(math.dist(rotate(seed[-1], 2*math.pi/z), seed[0]), 1e-12)
            # The outline runs from left to right, so the next tooth is turned clockwise.
            points = [rotate(p, -i*2*math.pi/z) for i in range(3) for p in seed[:-1]]
            segments = list(zip(points, points[1:]))
            for i, (a, b) in enumerate(segments):
                for c, d in segments[i+2:]:
                    self.assertFalse(intersects(a, b, c, d))

    def test_area_formula_matches_the_outline(self):
        for z in (8, 12, 60):
            g = build_pulley(z, .01, M, .2, .12)
            outline = pulley_outline(g, samples=4000)
            polygon = sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(outline, outline[1:]))/2
            # The outline runs clockwise (left to right over the top); one tooth's
            # sector closes through the centre.
            self.assertAlmostEqual(-polygon*z, pulley_area(g), places=6)

    def test_saved_expressions_follow_all_six_inputs(self):
        g = build_pulley(12, .01, M, .2, .12)
        compiler = InlineExpressions(g.parameters, [g.name(k) for k in PULLEY_INPUT_KEYS])
        names = [name for key in ('A', 'B', 'G') for name in g.left[key]]
        expressions = {name: compiler.expression(name) for name in names}
        for values in ((12, .01, M, .2, .12, DEFAULT_FLANK_ANGLE), (40, .02, .3/math.pi, .15, .09, .2),
                       (200, 0, M, .2, .12, 0)):
            expected = build_pulley(*values)
            env = {g.name(k): v for k, v in zip(PULLEY_INPUT_KEYS, values)}
            for name, expression in expressions.items():
                self.assertAlmostEqual(evaluate(expression, env), expected.values[name], places=12)

    def test_five_legacy_values_use_the_belts_default_flank_angle(self):
        g = build_pulley_from_inputs((12, .01, M, .2, .12))
        self.assertAlmostEqual(value(g, 'flank_angle'), math.radians(20))

    def test_invalid_inputs_are_rejected(self):
        for values in ((7, .01, M, .2, .12), (513, .01, M, .2, .12), (12.5, .01, M, .2, .12),
                       (12, -.01, M, .2, .12), (12, P/4, M, .2, .12), (12, .01, 0, .2, .12),
                       (12, .01, M, 0, .12), (12, .01, M, .2, 0), (12, .01, M, .2, .12, math.pi/2),
                       (12, .01, M, .2, 1), (8, .01, M, 2, .12), (12, float('nan'), M, .2, .12)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                build_pulley(*values)


if __name__ == '__main__':
    unittest.main()
