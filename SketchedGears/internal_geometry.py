"""Unshifted internal involute teeth, sampled as lines, independent of Fusion.

Lengths are cm and angles radians. No invented extension below the base circle:
combinations with an internal tip below the base circle are rejected.
"""
import math
import re

from .geometry import (ParametricShape,DEFAULT_PRESSURE_ANGLE,MAX_TEETH,
                       FLANK_SEGMENTS,TIP_SEGMENTS,_round_root)

INTERNAL_INPUT_KEYS = ('teeth','module','fillet','pressure_angle','backlash','back_thickness')
MIN_INTERNAL_TEETH = 8


def build_internal_gear(teeth,module,root_fillet,pressure_angle=DEFAULT_PRESSURE_ANGLE,
                        backlash=0,back_thickness=.2,prefix='Ring01'):
    if not all(math.isfinite(v) for v in (teeth,module,root_fillet,pressure_angle,backlash,back_thickness)):
        raise ValueError('All internal gear inputs must be finite numbers.')
    if int(teeth) != teeth or not MIN_INTERNAL_TEETH <= teeth <= MAX_TEETH:
        raise ValueError(f'Number Of Teeth must be an integer from {MIN_INTERNAL_TEETH} to {MAX_TEETH}; evaluated value: {teeth!r}.')
    if min(module,root_fillet,back_thickness) <= 0:
        raise ValueError('Module, Root Fillet Radius and Back Thickness must be greater than zero.')
    if not 0 < pressure_angle < math.pi/4:
        raise ValueError('Pressure Angle must be greater than 0° and less than 45°.')
    if backlash < 0:
        raise ValueError('Backlash must be zero or greater.')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',prefix):
        raise ValueError('Invalid internal gear name.')
    minimum = math.floor(2/(1-math.cos(pressure_angle)))+1
    if teeth < minimum:
        raise ValueError(f'The internal tooth tip must be outside its base circle. Use at least {minimum} teeth at this Pressure Angle, or increase Pressure Angle.')

    g = ParametricShape(prefix)
    for key,unit,value in zip(INTERNAL_INPUT_KEYS,('','mm','mm','deg','mm','mm'),
                              (teeth,module,root_fillet,pressure_angle,backlash,back_thickness)):
        suffix = 'rad' if key == 'pressure_angle' else ('' if key == 'teeth' else 'cm')
        g.add(key,unit,f'{value:.17g} {suffix}'.strip())
    z,m,f,alpha,b,wall = [g.name(k) for k in INTERNAL_INPUT_KEYS]
    diameter = g.add('pitch','cm',f'{m}*{z}')
    rp = g.add('rp','cm',f'{diameter}/2')
    rb = g.add('rb','cm',f'{rp}*cos({alpha})')
    tip = g.add('tip_radius','cm',f'{rp}-{m}')
    root = g.add('root_radius','cm',f'{rp}+1.25*{m}')
    g.add('outer_radius','cm',f'{root}+{wall}')
    inv_alpha = g.add('inv_alpha','',f'tan({alpha})-{alpha}/(1 rad)')

    def half_angle(key,radius):
        t = g.add(key+'t','',f'sqrt(max(0;({radius}/{rb})*({radius}/{rb})-1))')
        # Internal tooth thickness grows towards the outside: opposite to spur.
        return g.add(key+'a','rad',f'(PI/(2*{z})-{b}/{diameter}-{inv_alpha}+{t})*(1 rad)-acos({rb}/{radius})')

    root_angle = half_angle('root_',root)
    tip_angle = half_angle('tip_',tip)
    if g.values[tip_angle] <= 0:
        raise ValueError('Pressure Angle and Backlash leave no internal tooth thickness at the tip.')
    if not 0 < g.values[root_angle] < math.pi/teeth:
        raise ValueError('The internal tooth roots fill the entire sector. Reduce Pressure Angle.')
    boundary = g.polar('boundary_',root,f'45 deg-(PI/{z})*(1 rad)')
    corner = g.polar('corner_',root,f'45 deg-{root_angle}')
    flank = []
    for i in range(1,FLANK_SEGMENTS+1):
        radius = g.add(f'flank{i}_r','cm',f'{root}+({tip}-{root})*{i}/{FLANK_SEGMENTS}')
        angle = half_angle(f'flank{i}_',radius)
        flank.append(g.polar(f'flank{i}_',radius,f'45 deg-{angle}'))
    rounded = _round_root(g,boundary,corner,flank[0])
    left = [boundary]+rounded+flank
    crown = [g.polar(f'crown{i}_',tip,f'45 deg-{tip_angle}+2*{tip_angle}*{i}/{TIP_SEGMENTS}')
             for i in range(1,TIP_SEGMENTS)]
    right = [g.point(f'mirror{i}_',p[1],p[0]) for i,p in enumerate(reversed(left))]
    g.points = left+crown+right
    g.helper_points = [corner,(g.name('root_cx'),g.name('root_cy'))]
    return g


def build_internal_gear_from_inputs(values,prefix='Ring01'):
    if len(values) != len(INTERNAL_INPUT_KEYS):
        raise ValueError('Expected six internal gear inputs.')
    return build_internal_gear(*values,prefix=prefix)
