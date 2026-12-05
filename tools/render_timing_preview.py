"""Show actual timing belt and matching wheel contours, at different scales."""
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from SketchedGears.belt_geometry import build_belt,build_timing_wheel


def outline(shape,z):
    points=[]
    for i in range(z):
        a=i*2*math.pi/z;c,s=math.cos(a),math.sin(a)
        for p in shape.points[:-1]:
            x,y=shape.xy(p);points.append((x*c-y*s,x*s+y*c))
    return points


def render():
    belt=build_belt(64,.2,.2,.12)
    definitions=[(belt,64,275,300,32,'64T Timing Belt'),
                 (build_timing_wheel(12,.01,.2,.2,.12),12,690,265,80,'12T Timing Pulley'),
                 (build_timing_wheel(200,.01,.2,.2,.12),200,1055,300,9,'200T Timing Pulley')]
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1310" height="620" viewBox="0 0 1310 620">',
         '<rect width="1310" height="620" fill="#f8fafc"/>',
         '<g font-family="sans-serif" fill="#172033"><text x="24" y="32" font-size="22">Matched timing family — mathematical preview</text>',
         '<text x="24" y="58" font-size="14">Pitch 6.283 mm · Thickness 2 mm · Tooth height 1.2 mm · Wheels: clearance 0.1 mm</text></g>']
    for shape,z,cx,cy,scale,label in definitions:
        if shape is belt:
            r=shape.values[shape.name('outer_radius')]*scale
            svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#cbd5e1" stroke="#334155"/>')
        points=' '.join(f'{cx+x*scale:.3f},{cy-y*scale:.3f}' for x,y in outline(shape,z))
        svg.append(f'<polygon points="{points}" fill="'+('#f8fafc' if shape is belt else '#bfdbfe')+'" stroke="#334155" stroke-width="1.3"/>')
        r=shape.values[shape.name('rp')]*scale
        svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#d97706" stroke-dasharray="6 5"/>')
        svg.append(f'<text x="{cx}" y="555" text-anchor="middle" font-family="sans-serif" font-size="17">{label}</text>')
    svg.append('<text x="24" y="598" font-family="sans-serif" font-size="14" fill="#475569">Different display scales · Orange: shared pitch-line convention · Physical TPU fit remains unverified</text></svg>')
    target=Path(__file__).resolve().parents[1]/'docs'/'timing-preview.svg'
    target.write_text('\n'.join(svg),encoding='utf-8');print(target)


if __name__=='__main__':render()
