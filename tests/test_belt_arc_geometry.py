"""Analytic checks for the new native arc belt, independent of Fusion's solver."""
import math
import unittest

from SketchedGears.belt_arc_geometry import (
    build_arc_belt, build_arc_belt_from_inputs, ARC_BELT_INPUT_KEYS, DEFAULT_FLANK_ANGLE)
from SketchedGears.geometry import InlineExpressions
from test_local_parameters import calculate


class ArcBeltGeometryTests(unittest.TestCase):
    def test_every_supported_count_has_four_curves_and_matching_sector_ends(self):
        for count in range(8,513):
            with self.subTest(teeth=count):
                g=build_arc_belt(count,.5/math.pi,.3,.12)
                v=lambda key:g.values[g.name(key)]
                self.assertEqual(g.curve_types,('arc','line','arc','line'))
                self.assertEqual(len(g.points),5)
                self.assertAlmostEqual(v('root_angle'),math.pi/count)
                self.assertAlmostEqual(v('outer_radius')-v('root_radius'),.3)
                self.assertAlmostEqual(v('root_radius')-v('tip_radius'),.12)
                self.assertAlmostEqual(2*math.pi*v('rp'),count*.5)
                a,b,c,d,e=[g.xy(p) for p in g.points]
                ca,sa=math.cos(2*math.pi/count),math.sin(2*math.pi/count)
                self.assertLess(math.dist(e,(a[0]*ca-a[1]*sa,a[0]*sa+a[1]*ca)),1e-10)
                for root,tip in ((b,c),(e,d)):
                    line=(tip[0]-root[0],tip[1]-root[1]);length=math.hypot(*line)
                    cosine=-(root[0]*line[0]+root[1]*line[1])/(math.hypot(*root)*length)
                    self.assertAlmostEqual(cosine,math.cos(DEFAULT_FLANK_ANGLE),places=10)
                    self.assertAlmostEqual(length,v('flank_length'),places=11)
                self.assertGreater(v('tip_angle'),0)
                self.assertGreater(g.material_area,2*math.pi*v('rp')*.3)
                self.assertGreater(g.inner_area,0)

    def test_near_intersection_excludes_the_long_cross_ring_chord(self):
        for count in (8,60,100,170,180,224,225,230,285,512):
            for degrees in (0,10,20,30):
                g=build_arc_belt(count,.5/math.pi,.2,.12,math.radians(degrees))
                r=g.values[g.name('root_radius')];s=g.values[g.name('tip_radius')]
                phi=math.radians(degrees)
                disc=math.sqrt(s*s-r*r*math.sin(phi)**2)
                near,far=r*math.cos(phi)-disc,r*math.cos(phi)+disc
                self.assertAlmostEqual(g.values[g.name('flank_length')],near,places=11)
                self.assertLess(near,far)

    def test_persisted_drivers_follow_all_five_inputs(self):
        initial=build_arc_belt(60,.5/math.pi,.2,.12,prefix='Belt')
        compiler=InlineExpressions(initial.parameters,[initial.name(k) for k in ARC_BELT_INPUT_KEYS])
        from SketchedGears.local_parameters import InputCodec
        codecs=[]
        for i,key in enumerate(ARC_BELT_INPUT_KEYS):
            codec=InputCodec.for_input(initial.parameters[i].unit,i)
            codecs.append(codec);compiler.bind(initial.name(key),codec.reference('input'+str(i)))
        keys=('pitch','root_radius','tip_radius','outer_radius','root_angle','flank_length','tip_angle')
        formulas={k:compiler.expression(initial.name(k)) for k in keys}
        for values in ((100,.5/math.pi,.3,.12,math.radians(20)),
                       (285,.6/math.pi,.2,.09,math.radians(30)),
                       (8,.5/math.pi,.2,.12,0),(512,.5/math.pi,.3,.12,math.radians(10))):
            expected=build_arc_belt_from_inputs(values,prefix='Belt')
            env={'input'+str(i):codec.encode_value(values[i]) for i,codec in enumerate(codecs)}
            for key,expr in formulas.items():
                self.assertAlmostEqual(calculate(expr,env),expected.values[expected.name(key)],places=9)

    def test_area_includes_true_arc_sectors_not_polygon_chords(self):
        g=build_arc_belt(60,.5/math.pi,.2,.12)
        v=lambda k:g.values[g.name(k)]
        a,b,c,d,e=[g.xy(p) for p in g.points]
        cross=lambda a,b:a[0]*b[1]-a[1]*b[0]
        polygon=60/2*sum(cross(p,q) for p,q in zip((a,b,c,d),(b,c,d,e)))
        arc_correction=60/2*(v('root_radius')**2*(v('root_angle')-math.sin(v('root_angle')))
                            +v('tip_radius')**2*(v('tip_angle')-math.sin(v('tip_angle'))))
        self.assertAlmostEqual(g.inner_area,polygon+arc_correction,places=10)
        self.assertGreater(arc_correction,0)

    def test_invalid_profiles_are_rejected_before_native_creation(self):
        for values in ((7,.1,.1,.06),(513,.1,.1,.06),(60,0,.2,.12),
                       (60,.1,-.2,.12),(60,.1,.2,0),(8,.1,2,.12),
                       (60,.1,.2,.12,-.1),(60,.1,.2,.12,math.pi/2),
                       (8,.1,.1,.2,math.radians(70)),(60,.1,.2,1),
                       (60,float('nan'),.2,.12)):
            with self.subTest(values=values),self.assertRaises(ValueError):
                build_arc_belt_from_inputs(values)
        with self.assertRaises(ValueError):build_arc_belt_from_inputs((60,.1))

    def test_four_value_api_calls_use_twenty_degrees(self):
        g=build_arc_belt_from_inputs((60,.5/math.pi,.2,.12))
        self.assertAlmostEqual(g.values[g.name('flank_angle')],math.radians(20))
