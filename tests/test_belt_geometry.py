import math
import unittest
from SketchedGears.belt_geometry import (build_belt,build_belt_from_inputs,build_timing_wheel,
    BELT_INPUT_KEYS,TIMING_WHEEL_INPUT_KEYS,ROOT_WIDTH_RATIO)
from SketchedGears.geometry import InlineExpressions
from test_inline_expressions import evaluate
from test_geometry import intersects


class TimingGeometryTests(unittest.TestCase):
    def test_belt_pitch_is_on_backing_midline(self):
        for z,m,t,h in ((8,.1,.1,.06),(64,5/math.pi/10,.2,.12),(200,.2,.2,.15),(512,.1,.1,.06)):
            b=build_belt(z,m,t,h)
            v=lambda k:b.values[b.name(k)]
            self.assertAlmostEqual(v('rp'),m*z/2)
            self.assertAlmostEqual(2*math.pi*v('rp'),z*math.pi*m)
            self.assertAlmostEqual((v('root_radius')+v('outer_radius'))/2,v('rp'))
            self.assertAlmostEqual(v('outer_radius')-v('root_radius'),t)
            self.assertAlmostEqual(v('root_radius')-v('tip_radius'),h)
            self.assertEqual([p.name for p in b.parameters[:4]],[b.name(k) for k in BELT_INPUT_KEYS])
            self.assertAlmostEqual(v('tooth_width'),ROOT_WIDTH_RATIO*math.pi*m)
            self.assertAlmostEqual(v('tip_width'),v('tooth_width')-2*h*math.tan(math.radians(20)))

    def test_one_belt_rewraps_to_both_12_and_200_tooth_matching_wheels(self):
        belt=build_belt(64,.2,.2,.12)
        R=belt.values[belt.name('rp')]
        for n in (8,12,24,200,512):
            wheel=build_timing_wheel(n,0,.2,.2,.12)
            r=wheel.values[wheel.name('rp')]
            for flat,target in zip(belt.flat_points,wheel.points):
                x,print_radius=belt.xy(flat)
                inward=R-print_radius
                angle=math.pi/4+x/r
                rewrapped=((r-inward)*math.cos(angle),(r-inward)*math.sin(angle))
                self.assertLess(math.dist(rewrapped,wheel.xy(target)),1e-11)
            # A full wheel turn contains n neutral-line pitches, independent of N.
            self.assertAlmostEqual(2*math.pi*r/n,math.pi*.2)

    def test_clearance_opens_grooves_without_changing_pitch(self):
        for z in (12,200):
            zero=build_timing_wheel(z,0,.2,.2,.12)
            c=.01;w=build_timing_wheel(z,c,.2,.2,.12)
            v=lambda g,k:g.values[g.name(k)]
            self.assertEqual(v(zero,'pitch'),v(w,'pitch'))
            self.assertAlmostEqual(v(zero,'land_radius')-v(w,'land_radius'),c)
            self.assertAlmostEqual(v(zero,'groove_radius')-v(w,'groove_radius'),c)
            self.assertAlmostEqual(v(w,'groove_half_root')-v(zero,'groove_half_root'),c)
            self.assertEqual([p.name for p in w.parameters[:5]],[w.name(k) for k in TIMING_WHEEL_INPUT_KEYS])
            # Compare actual polygonal contours radially, including the flanks.
            def radial(g,angle):
                u=(math.cos(angle),math.sin(angle))
                points=[g.xy(p) for p in g.points]
                for a,b in zip(points,points[1:]):
                    if math.atan2(a[1],a[0])-1e-12 <= angle <= math.atan2(b[1],b[0])+1e-12:
                        d=(b[0]-a[0],b[1]-a[1])
                        return (a[0]*d[1]-a[1]*d[0])/(u[0]*d[1]-u[1]*d[0])
                raise AssertionError('Angle outside sector')
            for i in range(101):
                angle=math.pi/4-math.pi/z+2*math.pi/z*i/100
                self.assertLess(radial(w,angle),radial(zero,angle)+1e-12)

    def test_patterns_close_without_crossings(self):
        for g,z in ((build_belt(64,.2,.2,.12),64),(build_timing_wheel(12,.01,.2,.2,.12),12),
                    (build_timing_wheel(200,.01,.2,.2,.12),200)):
            seed=[g.xy(p) for p in g.points]
            def rotate(p,a):
                x,y=p;return x*math.cos(a)-y*math.sin(a),x*math.sin(a)+y*math.cos(a)
            self.assertLess(math.dist(seed[-1],rotate(seed[0],2*math.pi/z)),1e-11)
            points=[rotate(p,i*2*math.pi/z) for i in range(3) for p in seed[:-1]]
            segments=list(zip(points,points[1:]))
            for i,(a,b) in enumerate(segments):
                for c,d in segments[i+2:]:self.assertFalse(intersects(a,b,c,d))

    def test_saved_belt_expressions_recompute_all_four_inputs(self):
        initial=build_belt(64,.2,.2,.12)
        c=InlineExpressions(initial.parameters,[initial.name(k) for k in BELT_INPUT_KEYS])
        formulas=[]
        for pair in initial.points:
            for name in pair:
                model='d'+str(len(formulas));formulas.append((name,c.expression(name),model));c.bind(name,model)
        for values in ((24,.1,.1,.06),(200,.15,.2,.09)):
            expected=build_belt_from_inputs(values)
            env={initial.name(k):v for k,v in zip(BELT_INPUT_KEYS,values)}
            for name,expression,model in formulas:
                value=evaluate(expression,env)
                self.assertAlmostEqual(value,expected.values[name],places=10)
                env[model]=value

    def test_55_to_56_and_100_keep_persisted_sector_endpoints_matched(self):
        initial = build_belt(55, .5/math.pi, .2, .12)
        compiler = InlineExpressions(initial.parameters, [initial.name(k) for k in BELT_INPUT_KEYS])
        coordinates = []
        for pair in initial.points:
            for name in pair:
                reference = 'd'+str(len(coordinates))
                coordinates.append((reference, compiler.expression(name)))
                compiler.bind(name, reference)
        for count in (55, 56, 100, 54, 55, 8, 512):
            env = {initial.name(k): value for k, value in zip(BELT_INPUT_KEYS,
                   (count, .5/math.pi, .2, .12))}
            values = []
            for reference, expression in coordinates:
                value = evaluate(expression, env)
                env[reference] = value
                values.append(value)
            first, last = values[:2], values[-2:]
            angle = 2*math.pi/count
            rotated = (first[0]*math.cos(angle)-first[1]*math.sin(angle),
                       first[0]*math.sin(angle)+first[1]*math.cos(angle))
            self.assertLess(math.dist(rotated, last), 1e-10)
            measured_span = math.atan(last[1]/last[0])-math.atan(first[1]/first[0])
            self.assertEqual(round(2*math.pi/measured_span), count)

    def test_wheel_expressions_follow_all_own_inputs(self):
        w=build_timing_wheel(12,.01,.2,.2,.12)
        c=InlineExpressions(w.parameters,[w.name(k) for k in TIMING_WHEEL_INPUT_KEYS])
        expressions={k:c.expression(w.name(k)) for k in ('pitch','land_radius','groove_radius')}
        for z,c_value,m,t,h in ((12,.01,.2,.2,.12),(24,.02,.15,.15,.09)):
            expected=build_timing_wheel(z,c_value,m,t,h)
            env={w.name(k):v for k,v in zip(TIMING_WHEEL_INPUT_KEYS,(z,c_value,m,t,h))}
            for key,expression in expressions.items():
                self.assertAlmostEqual(evaluate(expression,env),expected.values[expected.name(key)])
                self.assertNotIn('belt_',expression)

    def test_invalid_dimensions_and_grooves_are_rejected(self):
        for values in ((7,.2,.2,.12),(513,.2,.2,.12),(8.5,.2,.2,.12),(64,0,.2,.12),
                       (64,.2,0,.12),(64,.2,.2,0),(64,.2,.2,1),(8,.1,2,.06),
                       (64,float('nan'),.2,.12)):
            with self.assertRaises(ValueError):build_belt(*values)
        for c in (-.01,1,float('nan')):
            with self.assertRaises(ValueError):build_timing_wheel(12,c,.2,.2,.12)
