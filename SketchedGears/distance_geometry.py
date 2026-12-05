"""Open two-pulley pitch-line geometry and a persisted Newton solver graph.

No stretch, pretension, idlers, crossed belt or automatic wheel placement.
Lengths share any consistent unit (cm in Fusion). Requires nonoverlapping pitch
circles. Eight Newton steps start above the unique physical root.
"""
from dataclasses import dataclass
import math

NEWTON_STEPS = 8


def belt_length(centre,radius_one,radius_two):
    delta=abs(radius_one-radius_two)
    if centre <= delta or centre <= 0:
        raise ValueError('Centre distance must exceed the difference of pitch radii.')
    ratio=delta/centre
    return 2*centre*math.sqrt(1-ratio*ratio)+math.pi*(radius_one+radius_two)+2*delta*math.asin(ratio)


@dataclass(frozen=True)
class DistanceResult:
    centre: float
    iterations: tuple
    minimum_length: float


def centre_distance(length,radius_one,radius_two):
    if not all(math.isfinite(v) and v>0 for v in (length,radius_one,radius_two)):
        raise ValueError('Belt length and both pitch radii must be finite and positive.')
    lower=radius_one+radius_two
    minimum=belt_length(lower,radius_one,radius_two)
    if length < minimum and not math.isclose(length,minimum,rel_tol=1e-12):
        raise ValueError('The belt is too short for two nonoverlapping pitch circles. Increase belt Number Of Teeth or reduce wheel tooth counts.')
    c=(length-math.pi*(radius_one+radius_two))/2
    delta=abs(radius_one-radius_two)
    values=[c]
    for _ in range(NEWTON_STEPS):
        derivative=2*math.sqrt(1-(delta/c)**2)
        c-=(belt_length(c,radius_one,radius_two)-length)/derivative
        values.append(c)
    if c < lower and not math.isclose(c,lower,rel_tol=1e-10):
        raise ValueError('The computed pitch circles overlap.')
    if not math.isclose(belt_length(c,radius_one,radius_two),length,rel_tol=1e-10):
        raise ValueError('The centre-distance solver did not converge.')
    return DistanceResult(c,tuple(values),minimum)


def initial_expression(length,one,two):
    return f'(({length})-PI*(({one})+({two})))/2'


def step_expression(previous,length,one,two):
    delta=f'abs(({one})-({two}))'
    ratio=f'(({delta})/({previous}))'
    tangent=f'sqrt(1-({ratio})*({ratio}))'
    perimeter=f'2*({previous})*({tangent})+PI*(({one})+({two}))+2*({delta})*(asin({ratio})/(1 rad))'
    return f'({previous})-(({perimeter})-({length}))/(2*({tangent}))'


def guarded_expression(result,length,one,two):
    """A zero denominator deliberately fails if pitch circles overlap."""
    minimum=f'(({one})+({two}))'
    delta=f'abs(({one})-({two}))'
    ratio=f'(({delta})/({minimum}))'
    perimeter=f'2*({minimum})*sqrt(1-({ratio})*({ratio}))+PI*({minimum})+2*({delta})*(asin({ratio})/(1 rad))'
    return f'({result})/if(({length})+0.0000000001 cm>=({perimeter});1;0)'


DISTANCE_INPUT_KEYS = ('module','belt_teeth','wheel_one_teeth','wheel_two_teeth')


def distance_from_inputs(values):
    module,belt_teeth,one,two = values
    if not math.isfinite(module) or module <= 0:
        raise ValueError('Module must be finite and greater than zero.')
    for label,count in (('Belt',belt_teeth),('Wheel 1',one),('Wheel 2',two)):
        if not math.isfinite(count) or int(count) != count or count < 8 or count > 512:
            raise ValueError(f'{label} Number Of Teeth must be an integer from 8 to 512; evaluated value: {count!r}.')
    return centre_distance(math.pi*module*belt_teeth,module*one/2,module*two/2)


def distance_input_shape(values,prefix):
    from .geometry import ParametricShape
    result=distance_from_inputs(values)
    shape=ParametricShape(prefix)
    for key,value in zip(DISTANCE_INPUT_KEYS,values):
        shape.add(key,'mm' if key=='module' else '',f'{value:.17g} cm' if key=='module' else str(value))
    shape.add('centre_distance','cm',f'{result.centre:.17g} cm')
    return shape
