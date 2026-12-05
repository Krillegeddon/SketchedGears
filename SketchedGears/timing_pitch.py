"""Translate timing UI pitch to the module used by persisted geometry."""
import math

TIMING_KINDS = frozenset(('timing-belt', 'timing-cogwheel', 'timing-distance-line'))


def module_expression(pitch):
    return f'({pitch}) / PI'


def pitch_expression(module):
    if module.startswith('(') and module.endswith(') / PI'):
        inner = module[1:-len(') / PI')]
        depth = 0
        for char in inner:
            depth += (char == '(') - (char == ')')
            if depth < 0:
                break
        else:
            if depth == 0:
                return inner
    return f'({module}) * PI'


def timing_input(key, value, expression):
    if key == 'module':
        return value / math.pi, module_expression(expression)
    return value, expression
