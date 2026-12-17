"""Internal gear tooth: the cogwheel's point/curve construction, turned inside out."""
import math
import unittest

from SketchedGears.internal_geometry import (build_internal_gear, build_internal_gear_from_inputs,
                                            internal_fillet_fits, internal_fillet_limit,
                                            minimum_teeth, INTERNAL_INPUT_KEYS)
from SketchedGears.geometry import build_tooth, tooth_outline, InlineExpressions, FIT_POINTS
from test_inline_expressions import evaluate
from test_geometry import intersects

ALPHA = math.radians(20)


def value(g, key):
    return g.values[g.name(key)]


def at(g, key):
    return g.xy(g.left[key])


def internal_angle(z, m, alpha, b, r):
    """Independent reference: polar angle of the left flank from +Y at radius r."""
    rb = m*z*math.cos(alpha)/2
    pressure = math.acos(rb/r)
    inv = lambda t: math.tan(t)-t
    return math.pi/(2*z)-b/(2*m*z)-inv(alpha)+inv(pressure)


class InternalGearTests(unittest.TestCase):
    def test_radii_and_material_thickness(self):
        for z, m, wall in ((34, .1, .2), (64, .2, .3), (128, .05, .1)):
            g = build_internal_gear(z, m, .004, back_thickness=wall)
            rp = z*m/2
            self.assertAlmostEqual(value(g, 'pitch'), z*m)
            self.assertAlmostEqual(value(g, 'rb'), rp*math.cos(ALPHA))
            self.assertAlmostEqual(value(g, 'ra'), rp-m)
            self.assertAlmostEqual(value(g, 'rf'), rp+1.2*m+.00508)
            self.assertAlmostEqual(value(g, 'rS'), rp+m)
            self.assertAlmostEqual(value(g, 'outer_radius')-value(g, 'rf'), wall)
            self.assertEqual([p.name for p in g.parameters[:6]], [g.name(k) for k in INTERNAL_INPUT_KEYS])
            outline = tooth_outline(g)
            radii = [math.hypot(*p) for p in outline]
            self.assertAlmostEqual(min(radii), value(g, 'ra'))
            self.assertAlmostEqual(max(radii), value(g, 'rf'))

    def test_flank_points_lie_on_the_internal_involute(self):
        for z, m, alpha, b in ((64, .1, ALPHA, 0), (34, .2, ALPHA, .01), (100, .05, math.radians(25), .002)):
            g = build_internal_gear(z, m, .004, alpha, b)
            for key in ('S', *FIT_POINTS, 'Q'):
                x, y = at(g, key)
                r = math.hypot(x, y)
                self.assertAlmostEqual(math.atan2(x, y), internal_angle(z, m, alpha, b, r), places=12)
            radii = [math.hypot(*at(g, k)) for k in ('S', *FIT_POINTS, 'Q')]
            self.assertAlmostEqual(radii[0], value(g, 'rS'))
            self.assertAlmostEqual(radii[-1], value(g, 'ra'))
            steps = [one-two for one, two in zip(radii, radii[1:])]
            for step in steps:
                self.assertAlmostEqual(step, steps[0])  # evenly spaced, inwards

    def test_involute_thickens_outwards_and_backlash_thins_teeth(self):
        for backlash in (0, .005):
            g = build_internal_gear(64, .1, .004, backlash=backlash)
            c = InlineExpressions(g.parameters, [g.name(k) for k in INTERNAL_INPUT_KEYS])
            c.bind(g.name('P1_r'), 'radius')
            expression = c.expression(g.name('P1_a'))
            env = {g.name(k): g.values[g.name(k)] for k in INTERNAL_INPUT_KEYS}
            rp = value(g, 'rp')
            half = lambda r: evaluate(expression, env | {'radius': r})
            # Total pair backlash: this gear is thinned by half of it.
            self.assertAlmostEqual(2*rp*half(rp), math.pi*.1/2-backlash/2)
            self.assertLess(half(value(g, 'ra')), half(rp))
            self.assertGreater(half(value(g, 'rS')), half(rp))

    def test_external_and_internal_involutes_share_rolling_contact(self):
        # Independent contact construction on the common line of action.
        # Contact phases must produce the same base-circle rolling distance.
        for degrees in (20, 25):
            alpha = math.radians(degrees)
            spur = build_tooth(24, .1, .004, pressure_angle=alpha)
            ring = build_internal_gear(64, .1, .004, pressure_angle=alpha)
            r, R = 1.2, 3.2
            compilers = []
            for g in (spur, ring):
                keys = INTERNAL_INPUT_KEYS if g is ring else INTERNAL_INPUT_KEYS[:5]
                c = InlineExpressions(g.parameters, [g.name(k) for k in keys])
                c.bind(g.name('P1_r'), 'contact_radius')
                inputs = {g.name(k): g.values[g.name(k)] for k in keys}
                compilers.append((c.expression(g.name('P1_a')), inputs))
            for distance in (-.1, -.05, 0, .05, .1):
                x, y = distance*math.sin(alpha), distance*math.cos(alpha)
                deltas = []
                for index, (radius, z) in enumerate(((r, 24), (R, 64))):
                    expression, inputs = compilers[index]
                    theta = math.atan2(y, radius+x)
                    half = evaluate(expression, inputs | {'contact_radius': math.hypot(radius+x, y)})
                    pitch_half = math.pi/(2*z)
                    deltas.append(theta-half+pitch_half if index == 0 else theta+half-pitch_half)
                self.assertAlmostEqual(r*deltas[0], R*deltas[1], places=12)

    def test_fillet_is_tangent_to_root_circle_and_line(self):
        for z, m, f, alpha in ((64, .1, .015, ALPHA), (34, .2, .03, ALPHA), (128, .05, .01, math.radians(14.5))):
            g = build_internal_gear(z, m, f, alpha)
            F, R, L, S = (at(g, k) for k in ('F', 'R', 'L', 'S'))
            rf = value(g, 'rf')
            self.assertAlmostEqual(math.dist(F, R), f, places=12)
            self.assertAlmostEqual(math.dist(F, L), f, places=12)
            self.assertAlmostEqual(math.hypot(*R), rf, places=12)
            self.assertAlmostEqual(math.hypot(*F), rf-f, places=12)  # inside the root circle
            # Line LS points outwards along the involute's tangent at S.
            line = math.atan2(L[0]-S[0], L[1]-S[1])
            self.assertAlmostEqual(line, value(g, 'S_psi'), places=7)
            self.assertAlmostEqual(line, value(g, 'S_direction'), places=10)
            self.assertAlmostEqual((F[0]-L[0])*(L[0]-S[0])+(F[1]-L[1])*(L[1]-S[1]), 0, places=12)
            self.assertGreater(math.hypot(*L), math.hypot(*S))
            self.assertLess(math.atan2(*R), math.atan2(*at(g, 'X')))

    def test_handle_candidates_follow_the_spline_from_s_to_q(self):
        g = build_internal_gear(64, .1, .015)
        h = value(g, 'handle_length')
        self.assertAlmostEqual(h, 12/13*(value(g, 'rS')-value(g, 'ra'))/(len(FIT_POINTS)+1), places=12)
        for point in ('S', 'Q'):
            fit = at(g, point)
            psi = value(g, point+'_psi')  # outward tangent; the spline runs inwards
            for suffix, scale in (('outhalf', .5), ('inhalf', -.5), ('outfull', 1), ('infull', -1)):
                end = at(g, point+suffix)
                self.assertAlmostEqual(math.dist(end, fit), abs(scale)*h, places=12)
                self.assertAlmostEqual(math.atan2(*(scale*(f-e) for e, f in zip(end, fit))), psi, places=7)

    def test_sectors_join_without_crossings(self):
        for z, angle in ((34, 20), (64, 14.5), (64, 20), (100, 25), (128, 20)):
            g = build_internal_gear(z, .1, .004, pressure_angle=math.radians(angle))
            seed = tooth_outline(g, samples=24)

            def rotate(p, a):
                x, y = p
                return x*math.cos(a)-y*math.sin(a), x*math.sin(a)+y*math.cos(a)
            # X' of one tooth is X of the next, counter-clockwise.
            self.assertLess(math.dist(rotate(seed[-1], 2*math.pi/z), seed[0]), 1e-12)
            outline = [rotate(p, -i*2*math.pi/z) for i in range(3) for p in seed[:-1]]
            segments = list(zip(outline, outline[1:]))
            for i, (a, b) in enumerate(segments):
                for c, d in segments[i+2:]:
                    self.assertFalse(intersects(a, b, c, d))

    def test_expressions_follow_all_six_inputs(self):
        initial = build_internal_gear(64, .1, .015, prefix='RingGear')
        compiler = InlineExpressions(initial.parameters, [initial.name(k) for k in INTERNAL_INPUT_KEYS])
        names = [n for pair in initial.points for n in pair]+[initial.name(k) for k in ('rp', 'outer_radius')]
        expressions = {name: compiler.expression(name) for name in names}
        for values in ((34, .1, .004, ALPHA, 0, .1), (64, .2, .01, math.radians(14.5), .005, .3),
                       (128, .15, .015, math.radians(25), .01, .2)):
            expected = build_internal_gear_from_inputs(values, initial.prefix)
            env = {initial.name(k): v for k, v in zip(INTERNAL_INPUT_KEYS, values)}
            for name, expression in expressions.items():
                self.assertAlmostEqual(evaluate(expression, env), expected.values[name], places=11)

    def test_fillet_limit_is_the_boundary(self):
        for z, m, alpha in ((64, .1, ALPHA), (34, .1, math.radians(25)), (128, .2, ALPHA)):
            limit = internal_fillet_limit(z, m, alpha, 0)
            self.assertGreater(limit, 0)
            self.assertTrue(internal_fillet_fits(z, m, limit*.999, alpha, 0))
            self.assertFalse(internal_fillet_fits(z, m, limit*1.001, alpha, 0))
            build_internal_gear(z, m, limit*.999, alpha)
            with self.assertRaisesRegex(ValueError, 'Root Fillet Radius is too large'):
                build_internal_gear(z, m, limit*1.001, alpha)

    def test_invalid_values_and_below_base_tips_are_rejected(self):
        valid = [64, .1, .004, ALPHA, 0, .2]
        for index, bad in ((0, 8), (0, 33), (0, 64.5), (0, 129), (1, 0), (2, 0), (2, 1),
                           (3, 0), (3, math.pi/4), (3, math.radians(40)), (4, -.1), (4, 1), (5, 0),
                           (1, float('nan'))):
            values = valid.copy()
            values[index] = bad
            with self.subTest(index=index, bad=bad), self.assertRaises(ValueError):
                build_internal_gear_from_inputs(values)
        self.assertEqual(minimum_teeth(math.radians(14.5)), 63)
        with self.assertRaisesRegex(ValueError, 'at least 63 teeth'):
            build_internal_gear(60, .1, .004, pressure_angle=math.radians(14.5))


if __name__ == '__main__':
    unittest.main()
