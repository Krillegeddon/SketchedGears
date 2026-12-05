"""Exercise the scalar bridge against default-distance and unit mismatch cases."""
import unittest
from SketchedGears.input_expressions import is_valid_expression, evaluate_expression
from SketchedGears.geometry import build_tooth_from_inputs


class Units:
    def __init__(self, default='mm'):
        self.default = default
        self.calls = []
        self.parameters = {'SmallGear_NumT': (12.0, ''), 'Gear_Mod': (0.2, 'cm')}

    def value(self, expression, unit):
        if expression.endswith(') * (1 cm)'):
            source = expression[1:-len(') * (1 cm)')]
            value, dimension = self.parameters.get(source, (None, ''))
            if value is None:
                if 'mm' in source or 'deg' in source:
                    raise ValueError('Not dimensionless')
                value = float(source)
            if dimension:
                raise ValueError('Multiplication produces incompatible units')
            assert unit == 'cm'
            return value
        if expression == 'Gear_Mod' and unit == 'mm':
            return 0.2
        raise ValueError('Default distance rejects scalar reference')

    def isValidExpression(self, expression, unit):
        self.calls.append((expression, unit))
        try:
            self.value(expression, unit)
            return True
        except ValueError:
            return False

    def evaluateExpression(self, expression, unit):
        return self.value(expression, unit)


class ScalarExpressionTests(unittest.TestCase):
    def test_user_parameter_is_not_validated_as_default_distance(self):
        for default in ('mm', 'in'):
            units = Units(default)
            self.assertTrue(is_valid_expression(units, 'SmallGear_NumT', ''))
            self.assertEqual(evaluate_expression(units, 'SmallGear_NumT', ''), 12)
            self.assertEqual(units.calls[-1], ('(SmallGear_NumT) * (1 cm)', 'cm'))

    def test_decimal_integer_is_accepted_but_fractional_teeth_rejected(self):
        units = Units()
        for expression in ('12', '12.00', 'SmallGear_NumT'):
            count = evaluate_expression(units, expression, '')
            build_tooth_from_inputs((count, .2, .015, .3490658503988659, 0))
        with self.assertRaises(ValueError):
            build_tooth_from_inputs((evaluate_expression(units, '12.5', ''), .2, .015, .3490658503988659, 0))

    def test_length_and_angle_are_rejected_as_scalars(self):
        units = Units()
        for expression in ('Gear_Mod', '12 mm', '20 deg'):
            self.assertFalse(is_valid_expression(units, expression, ''))

    def test_length_parameter_keeps_original_unit_handling(self):
        units = Units()
        self.assertTrue(is_valid_expression(units, 'Gear_Mod', 'mm'))
        self.assertEqual(units.calls[-1], ('Gear_Mod', 'mm'))
        self.assertEqual(evaluate_expression(units, 'Gear_Mod', 'mm'), .2)

    def test_storage_preserves_named_scalar_source_when_reading(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from test_sketch_storage import load_storage
        from SketchedGears.local_parameters import InputCodec
        store = load_storage()
        codec = InputCodec.for_input('', 0)
        record = {'unit': '', 'offset': codec.offset, 'scale': codec.scale,
                  'expression': 'SmallGear_NumT'}
        metadata = {'inputRecords': {'teeth': record}}
        parameter = SimpleNamespace(value=codec.encode_value(12))
        design = SimpleNamespace(unitsManager=Units())
        with patch.object(store, 'parameter_for', return_value=parameter):
            values, sources = store.read_inputs(design, object(), metadata)
        self.assertEqual(values['teeth'], 12)
        self.assertEqual(sources['teeth'], 'SmallGear_NumT')

    def test_native_roundoff_on_both_sides_of_integer_is_normalized(self):
        import math
        for value in (math.nextafter(12., 0.), math.nextafter(12., math.inf),
                      12.-1e-10, 12.+1e-10):
            units = Units()
            units.parameters['SmallGear_NumT'] = (value, '')
            count = evaluate_expression(units, 'SmallGear_NumT', '')
            self.assertEqual(count, 12)
            build_tooth_from_inputs((count, .2, .015, .3490658503988659, 0))

    def test_real_fraction_is_not_silently_rounded(self):
        for value in (12.000001, 12.1, 12.5):
            units = Units()
            units.parameters['SmallGear_NumT'] = (value, '')
            count = evaluate_expression(units, 'SmallGear_NumT', '')
            self.assertEqual(count, value)
            with self.assertRaisesRegex(ValueError, 'evaluated value:'):
                build_tooth_from_inputs((count, .2, .015, .3490658503988659, 0))

    def test_dimensioned_values_are_never_integer_normalized(self):
        units = Units()
        units.parameters['Gear_Mod'] = (.2, 'cm')
        self.assertEqual(evaluate_expression(units, 'Gear_Mod', 'mm'), .2)
