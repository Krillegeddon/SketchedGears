"""Analytic and whole-contour checks of the spline cogwheel tooth, without Fusion."""

import math
import unittest

from SketchedGears.geometry import (
    build_tooth, build_tooth_from_inputs, tooth_outline, fillet_fits, fillet_limit,
    MIN_TEETH, MAX_TEETH, INPUT_KEYS, FIT_POINTS, FILLET_MARGIN,
)


def rotate(p, angle):
    x, y = p
    c, s = math.cos(angle), math.sin(angle)
    return (x*c-y*s, x*s+y*c)


def intersects(a, b, c, d):
    def cross(p, q, r):
        return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    return cross(a, b, c)*cross(a, b, d) < -1e-18 and cross(c, d, a)*cross(c, d, b) < -1e-18


def involute_angle(z, m, alpha, b, r):
    """Independent reference: polar angle of the left flank from +Y at radius r."""
    rb = m*z*math.cos(alpha)/2
    pressure = math.acos(min(1.0, rb/r))
    inv = lambda t: math.tan(t)-t
    return math.pi/(2*z)-b/(2*m*z)+inv(alpha)-inv(pressure)


def involute_direction(z, m, alpha, b, r, h=1e-7):
    """Numerical outward tangent direction of the left flank, as an angle from +Y."""
    def point(radius):
        a = involute_angle(z, m, alpha, b, radius)
        return radius*math.sin(a), radius*math.cos(a)
    p1, p2 = point(r-h), point(r+h)
    return math.atan2(p2[0]-p1[0], p2[1]-p1[1])


def value(g, key):
    return g.values[g.name(key)]


def at(g, key):
    return g.xy(g.left[key])


ANGLES = (14.5, 20, 25)


class SplineToothTests(unittest.TestCase):
    def test_module_and_tooth_count_define_pitch_diameter(self):
        for z in (8, 10, 15, 24, 128):
            gear = build_tooth(z, .1, .004)
            self.assertAlmostEqual(value(gear, "pitch"), .1*z)
            self.assertAlmostEqual(value(gear, "rp"), .1*z/2)
            self.assertEqual(gear.parameters[1].name, gear.name("module"))
            self.assertEqual(gear.parameters[1].unit, "mm")
            self.assertNotIn(gear.name("pitch"), [p.name for p in gear.parameters[:len(INPUT_KEYS)]])

    def test_standard_radii(self):
        g = build_tooth(24, 4/24, .015)
        m = 4/24
        self.assertAlmostEqual(value(g, "ra"), 2+m)
        # Fusion SpurGear's dedendum: 1.2*m + 0.002 in.
        self.assertAlmostEqual(value(g, "rf"), 2-(1.2*m+.00508))
        for module in (.05, .1, .2, .3):
            gear = build_tooth(24, module, .004)
            self.assertAlmostEqual(value(gear, "rp")-value(gear, "rf"), 1.2*module+.0508/10)
        self.assertAlmostEqual(value(g, "rb"), 2*math.cos(math.radians(20)))

    def test_backlash_is_total_for_the_pair(self):
        # Pitch-circle tooth thickness is pi*m/2 - b/2, so two gears with the
        # same b leave exactly b of circular backlash at nominal centre distance.
        m, b = .2, .01
        for degrees in ANGLES:
            alpha = math.radians(degrees)
            thickness = []
            for z in (10, 15, 30):
                g = build_tooth(z, m, .004, pressure_angle=alpha, backlash=b)
                half = involute_angle(z, m, alpha, b, value(g, "rp"))
                self.assertAlmostEqual(value(g, "theta0")-(math.tan(alpha)-alpha), half, places=12)
                thickness.append(2*value(g, "rp")*half)
            for t in thickness:
                self.assertAlmostEqual(t, math.pi*m/2-b/2, places=12)
            self.assertAlmostEqual(math.pi*m-thickness[0]-thickness[1], b, places=12)

    def test_spline_points_lie_on_the_involute(self):
        for degrees in ANGLES:
            alpha = math.radians(degrees)
            for z in (8, 10, 18, 24, 40, 42, 64, 128):
                m, b = 4/z, .02/z
                g = build_tooth(z, m, .1*m, pressure_angle=alpha, backlash=b)
                for key in ("S", *FIT_POINTS, "Q"):
                    x, y = at(g, key)
                    r = math.hypot(x, y)
                    self.assertAlmostEqual(math.atan2(x, y), involute_angle(z, m, alpha, b, r), places=12)
                radii = [math.hypot(*at(g, key)) for key in ("S", *FIT_POINTS, "Q")]
                ra, rs = value(g, "ra"), value(g, "rS")
                for k, r in enumerate(radii):
                    self.assertAlmostEqual(r, rs+(ra-rs)*k/(len(FIT_POINTS)+1), places=12)

    def test_spline_starts_on_base_circle_or_above_fillet(self):
        for degrees in ANGLES:
            alpha = math.radians(degrees)
            for z in range(MIN_TEETH, MAX_TEETH+1, 7):
                m, f = .1, .015
                g = build_tooth(z, m, f, pressure_angle=alpha)
                rf, rb = value(g, "rf"), value(g, "rb")
                expected = max(rb, math.sqrt(rf*rf+2*rf*f)+.05*m)
                self.assertAlmostEqual(value(g, "rS"), expected, places=12)

    def test_root_fillet_is_tangent_to_root_circle_and_line(self):
        for degrees in ANGLES:
            alpha = math.radians(degrees)
            for z in (8, 12, 24, 40, 60, 128):
                for factor in (.1, .2, .38):
                    m = .1
                    f = factor*m
                    if not fillet_fits(z, m, f, alpha, 0):
                        continue
                    with self.subTest(degrees=degrees, z=z, fillet=factor):
                        g = build_tooth(z, m, f, pressure_angle=alpha)
                        rf = value(g, "rf")
                        F, R, L, S = (at(g, k) for k in "FRLS")
                        self.assertAlmostEqual(math.dist(F, R), f, places=12)
                        self.assertAlmostEqual(math.dist(F, L), f, places=12)
                        self.assertAlmostEqual(math.hypot(*F), rf+f, places=12)
                        self.assertAlmostEqual(math.hypot(*R), rf, places=12)
                        # R lies on the line O-F: tangent to the root circle.
                        self.assertAlmostEqual(R[0]*F[1]-R[1]*F[0], 0, places=12)
                        # F-L is perpendicular to line LS: tangent to the line.
                        line = (S[0]-L[0], S[1]-L[1])
                        self.assertAlmostEqual((L[0]-F[0])*line[0]+(L[1]-F[1])*line[1], 0, places=12)
                        self.assertGreaterEqual(math.hypot(*line), .05*m/2)
                        self.assertLessEqual(math.atan2(*R), FILLET_MARGIN*math.pi/z+1e-12)
                        # The fillet bulges into the tooth space, away from the flank.
                        self.assertGreater(math.atan2(*F), math.atan2(*L))

    def test_line_and_handles_follow_the_involute_tangent(self):
        for degrees in ANGLES:
            alpha = math.radians(degrees)
            for z, factor in ((8, .1), (24, .1), (40, .38), (60, .25), (128, .1)):
                m = 4/z
                if not fillet_fits(z, m, factor*m, alpha, 0):
                    continue
                g = build_tooth(z, m, factor*m, pressure_angle=alpha)
                L, S, Q = at(g, "L"), at(g, "S"), at(g, "Q")
                rs, rb, ra = value(g, "rS"), value(g, "rb"), value(g, "ra")
                line = math.atan2(S[0]-L[0], S[1]-L[1])
                # S_direction re-reads rS from S's dimensions; acos near 1 costs
                # ~1e-8 rad (sub-nanometre at the flank), so compare to 1e-7.
                self.assertAlmostEqual(line, value(g, "S_psi"), places=7)
                self.assertAlmostEqual(line, value(g, "S_direction"), places=10)
                if rs > rb + 1e-9:
                    # G1 continuity with the involute above the base circle.
                    self.assertAlmostEqual(line, involute_direction(z, m, alpha, 0, rs), places=6)
                else:
                    # Normal case: radial line, psi(rb) = phi(rb).
                    self.assertAlmostEqual(line, math.atan2(*S), places=7)
                self.assertAlmostEqual(math.atan2(value(g, "Q_dx"), value(g, "Q_dy")),
                                       involute_direction(z, m, alpha, 0, ra), places=6)
                h = value(g, "handle_length")
                self.assertAlmostEqual(h, 12/13*(ra-rs)/(len(FIT_POINTS)+1), places=12)
                for point, fit, direction in (("Q", Q, involute_direction(z, m, alpha, 0, ra)), ("S", S, line)):
                    for suffix, scale in (("outhalf", .5), ("inhalf", -.5), ("outfull", 1), ("infull", -1)):
                        end = at(g, point+suffix)
                        self.assertAlmostEqual(math.dist(end, fit), abs(scale)*h, places=12)
                        # Along the flank tangent: outwards for "out", inwards for "in".
                        self.assertAlmostEqual(math.atan2(*(scale*(e-f) for e, f in zip(end, fit))),
                                               direction, places=6)

    def test_handle_length_scales_the_users_formula_per_segment(self):
        # The user's (3/13)(ra - rb) was tuned for 4 spline segments: 12/13 of one segment.
        z, m, alpha = 24, .2, math.radians(20)
        g = build_tooth(z, m, .015, pressure_angle=alpha)
        self.assertEqual(value(g, "rS"), value(g, "rb"))
        users = 3*m*(z+2-z*math.cos(alpha))/26
        self.assertAlmostEqual(value(g, "handle_length"), users*4/(len(FIT_POINTS)+1), places=12)
        self.assertEqual(FIT_POINTS, tuple(f"P{k}" for k in range(1, 8)))

    def test_large_tooth_counts_start_above_the_base_circle(self):
        g = build_tooth(60, .1, .038)
        self.assertGreater(value(g, "rS"), value(g, "rb"))
        self.assertGreater(value(g, "rf"), 0)
        g = build_tooth(20, .1, .015)
        self.assertEqual(value(g, "rS"), value(g, "rb"))

    def test_every_supported_tooth_count_closes_and_stays_in_its_sector(self):
        for z in range(MIN_TEETH, MAX_TEETH+1):
            g = build_tooth(z, 4/z, .4/z)
            pts = tooth_outline(g, samples=6)
            self.assertLess(math.dist(rotate(pts[-1], 2*math.pi/z), pts[0]), 1e-12)
            for p in pts:
                self.assertGreater(p[1], 0)
                self.assertLessEqual(abs(math.atan2(p[0], p[1])), math.pi/z+1e-12)
            for i, (a, b) in enumerate(zip(pts, pts[1:])):
                for c, d in zip(pts[i+2:], pts[i+3:]):
                    self.assertFalse(intersects(a, b, c, d), f"Self intersection at z={z}")
            for key in ("X", "R", "L", "S", *FIT_POINTS, "Q", "Qinhalf"):
                # Every dimensioned left-flank magnitude stays positive.
                self.assertGreater(min(at(g, key)), 0, key)

    def assert_full_pattern(self, z, pressure_angle=math.radians(20), backlash=0):
        g = build_tooth(z, 4/z, .015, pressure_angle=pressure_angle, backlash=backlash)
        pts = tooth_outline(g, samples=12)
        outline = [rotate(p, -i*2*math.pi/z) for i in range(z) for p in pts[:-1]]
        edges = list(zip(outline, outline[1:]+outline[:1]))
        for i, (a, b) in enumerate(edges):
            for j in range(i+2, len(edges)):
                if i == 0 and j == len(edges)-1:
                    continue
                self.assertFalse(intersects(a, b, *edges[j]))
        area = abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in edges))/2
        rf, ra = value(g, "rf"), value(g, "ra")
        self.assertGreater(area, math.pi*rf*rf)
        self.assertLess(area, math.pi*ra*ra)

    def test_full_pattern_has_one_continuous_outline(self):
        for z in (8, 10, 24):
            for degrees in (14.5, 20, 25, 30):
                with self.subTest(teeth=z, degrees=degrees):
                    self.assert_full_pattern(z, math.radians(degrees), backlash=.04*4/z)

    def test_fixed_topology_and_expression_graph(self):
        a = build_tooth(24, 4/24, .015)
        others = [build_tooth(24, 40/24, .15), build_tooth(64, 4/24, .006),
                  build_tooth(10, 4/10, .015, pressure_angle=math.radians(25), backlash=.01)]
        for other in others:
            self.assertEqual(a.left, other.left)
            self.assertEqual(a.points, other.points)
            self.assertEqual(a.parameters[len(INPUT_KEYS):], other.parameters[len(INPUT_KEYS):])

    def test_flank_scales_with_module(self):
        # The involute flank scales exactly with module. The root does not: the
        # SpurGear dedendum 1.2*m + 0.0508 mm has a fixed part.
        a = build_tooth(24, 4/24, .015)
        b = build_tooth(24, 40/24, .15)
        self.assertEqual(value(a, "rS"), value(a, "rb"))
        for key in ("S", *FIT_POINTS, "Q", "Qinhalf"):
            for va, vb in zip(at(a, key), at(b, key)):
                self.assertAlmostEqual(10*va, vb)
        self.assertAlmostEqual(10*(value(a, "rp")-value(a, "rf"))-(value(b, "rp")-value(b, "rf")), 9*.00508)

    def test_backlash_rotates_flanks_without_changing_radii(self):
        b = .02
        for degrees in ANGLES:
            alpha = math.radians(degrees)
            original = build_tooth(24, 4/24, .015, pressure_angle=alpha)
            thinned = build_tooth(24, 4/24, .015, pressure_angle=alpha, backlash=b)
            for key in ("rp", "rb", "rf", "ra", "rS"):
                self.assertEqual(value(original, key), value(thinned, key))
            for key in ("S", *FIT_POINTS, "Q"):
                x0, y0 = at(original, key)
                x1, y1 = at(thinned, key)
                # Each flank turns by b/(2d); pitch thickness shrinks by b/2.
                self.assertAlmostEqual(math.atan2(x0, y0)-math.atan2(x1, y1), b/(2*4), places=12)

    def test_fillet_limit_is_the_validation_boundary(self):
        for degrees, z in ((20, 24), (25, 40), (25, 80), (14.5, 128)):
            alpha = math.radians(degrees)
            m = .1
            limit = fillet_limit(z, m, alpha, 0)
            self.assertGreater(limit, 0)
            build_tooth(z, m, limit*.999, pressure_angle=alpha)
            with self.assertRaisesRegex(ValueError, "Root Fillet Radius is too large"):
                build_tooth(z, m, limit*1.001, pressure_angle=alpha)
            self.assertAlmostEqual(value(build_tooth(z, m, limit*.5, pressure_angle=alpha), "fillet_limit"), limit)

    def test_large_fillets_at_large_pressure_angles_are_rejected(self):
        with self.assertRaisesRegex(ValueError, r"Use less than [\d.]+ mm"):
            build_tooth(40, .1, .038, pressure_angle=math.radians(25))
        build_tooth(40, .1, .015, pressure_angle=math.radians(25))

    def test_invalid_angles_and_excessive_backlash_are_rejected(self):
        for angle in (0, -.1, math.pi/4, math.pi/2, math.inf, math.nan):
            with self.subTest(angle=angle), self.assertRaises(ValueError):
                build_tooth(24, 4/24, .015, pressure_angle=angle)
        for backlash in (-.01, math.inf, math.nan, 1):
            with self.subTest(backlash=backlash), self.assertRaises(ValueError):
                build_tooth(24, 4/24, .015, backlash=backlash)
        with self.assertRaisesRegex(ValueError, "tooth thickness at the tip"):
            build_tooth(8, 4/8, .015, pressure_angle=math.radians(30), backlash=.2)

    def test_three_inputs_use_default_angle_and_backlash(self):
        short = build_tooth_from_inputs((10, .4, .015), "Gear")
        full = build_tooth_from_inputs((10, .4, .015, math.radians(20), 0), "Gear")
        self.assertEqual(short.values, full.values)
        with self.assertRaises(ValueError):
            build_tooth_from_inputs((10, 4, .015, .2))

    def test_invalid_inputs_are_rejected(self):
        for inputs in ((7, .1, .01), (129, .1, .01), (24.5, .1, .01), (24, 0, .01), (24, -.1, .01),
                       (24, .1, 0), (24, .1, -1), (24, .1, 1), (24, math.inf, .01),
                       (math.nan, 4, .01)):
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                build_tooth(*inputs)
        with self.assertRaises(ValueError):
            build_tooth(24, 4, .01, prefix="not a valid name")


if __name__ == "__main__":
    unittest.main()
