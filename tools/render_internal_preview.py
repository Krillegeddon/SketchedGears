"""Actual internal and external involute contours at nominal centre distance."""
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from SketchedGears.internal_geometry import build_internal_gear
from SketchedGears.geometry import build_tooth,tooth_outline


def outline(gear,z,phase=0,offset=(0,0)):
    """Whole contour with one tooth centred at angle `phase` from +X."""
    seed = tooth_outline(gear,samples=16)[:-1]
    points = []
    for i in range(z):
        # tooth_outline runs clockwise over a tooth along +Y; the next tooth lies clockwise.
        a = phase-math.pi/2-i*2*math.pi/z
        c,s = math.cos(a),math.sin(a)
        points.extend((offset[0]+x*c-y*s,offset[1]+x*s+y*c) for x,y in seed)
    return points


def render():
    ring = build_internal_gear(64,.1,.015)
    spur = build_tooth(24,.1,.004)
    # Set one ideal involute flank of each gear through the pitch contact point.
    inner = outline(ring,64,math.pi/(2*64))
    pinion = outline(spur,24,-math.pi/(2*24),(2,0))
    def points(contour):
        return ' '.join(f'{430+x*100:.3f},{425-y*100:.3f}' for x,y in contour)
    outer = ring.values[ring.name('outer_radius')]*100
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="860" height="850" viewBox="0 0 860 850">
<rect width="860" height="850" fill="#f8fafc"/>
<g font-family="sans-serif" fill="#172033"><text x="24" y="32" font-size="22">Sketched Internal Gear — mathematical preview</text>
<text x="24" y="57" font-size="14">64 / 24 teeth · Module 1 mm · Pressure angle 20° · Centre distance 20 mm</text></g>
<circle cx="430" cy="425" r="{outer}" fill="#cbd5e1" stroke="#334155" stroke-width="1.5"/>
<polygon points="{points(inner)}" fill="#f8fafc" stroke="#334155" stroke-width="1.3"/>
<polygon points="{points(pinion)}" fill="#bfdbfe" stroke="#1d4ed8" stroke-width="1.3"/>
<g fill="none" stroke="#d97706" stroke-dasharray="6 5"><circle cx="430" cy="425" r="320"/>
<circle cx="630" cy="425" r="120"/></g>
<g fill="#2563eb"><circle cx="430" cy="425" r="4"/><circle cx="630" cy="425" r="4"/></g>
<text x="24" y="824" font-family="sans-serif" font-size="14" fill="#475569">Arcs, tangent fillets and involute flanks · Not a Fusion or manufacturing validation</text>
</svg>'''
    target = Path(__file__).resolve().parents[1]/'docs'/'internal-gear-preview.svg'
    target.write_text(svg,encoding='utf-8')
    print(target)


if __name__ == '__main__':
    render()
