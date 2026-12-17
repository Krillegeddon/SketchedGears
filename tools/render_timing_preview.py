"""Show the arc Timing Belt and matching Timing Pulley contours, at different scales."""
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from SketchedGears.belt_arc_geometry import build_arc_belt
from SketchedGears.pulley_geometry import build_pulley,pulley_outline

PITCH = .5  # cm


def belt_period(belt,samples=12):
    """One period of the belt's inner contour: root arc, flank, tip arc, flank."""
    corners=[belt.xy(p) for p in belt.points]
    points=[]
    for i,((ax,ay),(bx,by)) in enumerate(zip(corners,corners[1:])):
        if belt.curve_types[i]=='arc':
            r=math.hypot(ax,ay);a=math.atan2(ay,ax);b=math.atan2(by,bx)
            points+=[(r*math.cos(a+(b-a)*k/samples),r*math.sin(a+(b-a)*k/samples)) for k in range(samples)]
        else:
            points.append((ax,ay))
    return points


def pattern(seed,z,step):
    points=[]
    for i in range(z):
        a=i*step;c,s=math.cos(a),math.sin(a)
        points+=[(x*c-y*s,x*s+y*c) for x,y in seed]
    return points


def render():
    m=PITCH/math.pi
    belt=build_arc_belt(64,m,.2,.12)
    definitions=[(belt,pattern(belt_period(belt),64,2*math.pi/64),275,300,40,'64T Timing Belt')]
    for z,cx,cy,scale,label in ((12,690,265,95,'12T Timing Pulley'),(200,1055,300,13,'200T Timing Pulley')):
        pulley=build_pulley(z,.01,m,.2,.12)
        # The outline runs left to right over the tooth; the next tooth lies clockwise.
        definitions.append((pulley,pattern(pulley_outline(pulley,8)[:-1],z,-2*math.pi/z),cx,cy,scale,label))
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1310" height="620" viewBox="0 0 1310 620">',
         '<rect width="1310" height="620" fill="#f8fafc"/>',
         '<g font-family="sans-serif" fill="#172033"><text x="24" y="32" font-size="22">Matched timing family — mathematical preview</text>',
         '<text x="24" y="58" font-size="14">Pitch 5 mm · Thickness 2 mm · Tooth height 1.2 mm · Flank angle 20° · Pulleys: clearance 0.1 mm</text></g>']
    for shape,outline,cx,cy,scale,label in definitions:
        if shape is belt:
            r=shape.values[shape.name('outer_radius')]*scale
            svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#cbd5e1" stroke="#334155"/>')
        points=' '.join(f'{cx+x*scale:.3f},{cy-y*scale:.3f}' for x,y in outline)
        svg.append(f'<polygon points="{points}" fill="'+('#f8fafc' if shape is belt else '#bfdbfe')+'" stroke="#334155" stroke-width="1.3"/>')
        r=shape.values[shape.name('rp')]*scale
        svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#d97706" stroke-dasharray="6 5"/>')
        svg.append(f'<text x="{cx}" y="555" text-anchor="middle" font-family="sans-serif" font-size="17">{label}</text>')
    svg.append('<text x="24" y="598" font-family="sans-serif" font-size="14" fill="#475569">Different display scales · Orange: pitch line (belt backing midline) · Physical TPU fit remains unverified</text></svg>')
    target=Path(__file__).resolve().parents[1]/'docs'/'timing-preview.svg'
    target.write_text('\n'.join(svg),encoding='utf-8');print(target)


if __name__=='__main__':render()
