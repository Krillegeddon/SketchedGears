"""One native dimension, persisted formulas and independence from helper geometry."""
import importlib.util
import math
import re
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from SketchedGears.length_geometry import centre_distance, length_expression
import test_distance_backend as distance_fixtures
from test_sketch_storage import Attributes


def evaluate(formula, env):
    formula = re.sub(r'(\d+(?:\.\d+)?)\s+(cm|mm)\b', r'(\1*\2)', formula)
    return eval(formula.replace('^', '**'), {'__builtins__': {}},
                {'sqrt': math.sqrt, 'PI': math.pi, 'cm': 1, 'mm': .1, **env})


class LengthFormulaTests(unittest.TestCase):
    def test_persisted_formula_follows_all_four_shared_inputs(self):
        formula = length_expression(dict(pitch='Pitch', belt_teeth='Belt',
            wheel_one_teeth='One', wheel_two_teeth='Two'))
        for values in ((.5, 55, 12, 35), (.5, 100, 12, 35), (.2, 64, 24, 12), (.5, 55, 24, 24)):
            self.assertAlmostEqual(evaluate(formula, dict(zip(('Pitch', 'Belt', 'One', 'Two'), values))),
                                   centre_distance(values), places=12)
        self.assertAlmostEqual(centre_distance((5, 55, 12, 35)), 76.56228335454556)
        self.assertAlmostEqual(centre_distance((5, 55, 24, 24)), 77.5)

    def test_input_expressions_remain_parenthesized(self):
        formula = length_expression(dict(pitch='Pitch / 2', belt_teeth='Base + 1',
            wheel_one_teeth='One + 2', wheel_two_teeth='Two - 3'))
        self.assertAlmostEqual(evaluate(formula, dict(Pitch=1, Base=54, One=10, Two=38)),
                               centre_distance((.5, 55, 12, 35)))

    def test_signed_adjustment_is_a_live_length_expression(self):
        sources = dict(pitch='5 mm', belt_teeth='55', wheel_one_teeth='12',
                       wheel_two_teeth='35', adjustment='Adjustment - 0.1 mm')
        formula = length_expression(sources)
        for adjustment_mm in (-.5, 0, .5):
            value = evaluate(formula, dict(Adjustment=adjustment_mm/10))
            self.assertAlmostEqual(value, centre_distance((.5, 55, 12, 35, (adjustment_mm-.1)/10)))
            self.assertAlmostEqual(value-centre_distance((.5, 55, 12, 35)), (adjustment_mm-.1)/10)
        with self.assertRaisesRegex(ValueError, 'too close'):
            centre_distance((.5, 55, 12, 35, -100))
        with self.assertRaisesRegex(ValueError, 'finite'):
            centre_distance((.5, 55, 12, 35, float('nan')))

    def test_invalid_or_overlapping_layouts_are_rejected(self):
        for values in ((0, 55, 12, 35), (.5, 55.5, 12, 35), (.5, 55, 0, 35),
                       (.5, 20, 12, 35), (.5, 30, 12, 35), (float('nan'), 55, 12, 35)):
            with self.assertRaises(ValueError):
                centre_distance(values)


class LengthBackendTests(unittest.TestCase):
    def setUp(self):
        self.fixture = distance_fixtures.DistanceBackendTests()
        self.fixture.setUp()
        f = self.fixture
        spec = importlib.util.spec_from_file_location('SketchedGears._length_under_test',
            Path(__file__).resolve().parents[1]/'SketchedGears'/'length_backend.py')
        self.backend = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'adsk': f.backend.adsk, 'adsk.fusion': f.backend.adsk.fusion,
                                     'SketchedGears.distance_backend': f.backend}):
            spec.loader.exec_module(self.backend)
        self.values = (.5, 55, 12, 35)
        self.sources = dict(pitch='5 mm', belt_teeth='55', wheel_one_teeth='12', wheel_two_teeth='35')

    def apply(self):
        f = self.fixture
        return self.backend.constrain_length(f.design, f.layout, f.line, self.values, self.sources)

    def test_one_dimension_no_helpers_metadata_or_compute_all(self):
        f = self.fixture
        before = len(f.layout.circles)
        self.apply()
        self.assertEqual(len(f.layout.sketchDimensions), 1)
        self.assertEqual(len(f.layout.circles), before)
        self.assertTrue(f.line.isConstruction)
        self.assertFalse(f.line.attributes.data)
        self.assertAlmostEqual(evaluate(f.layout.sketchDimensions[0].parameter.expression, {}),
                               centre_distance(self.values))

    def test_existing_dimension_is_reused_and_shared_names_preserved(self):
        self.apply()
        dimension = self.fixture.layout.sketchDimensions[0]
        self.sources.update(pitch='Belt_Pitch', belt_teeth='Belt_T')
        self.apply()
        self.assertIs(self.fixture.layout.sketchDimensions[0], dimension)
        self.assertEqual(len(self.fixture.layout.sketchDimensions), 1)
        self.assertIn('Belt_Pitch', dimension.parameter.expression)
        self.assertIn('Belt_T', dimension.parameter.expression)

    def test_adjustment_parameter_is_stored_in_the_same_dimension(self):
        self.values = (*self.values, -.05)
        self.sources['adjustment'] = '-0.5 mm'
        self.assertAlmostEqual(self.apply(), centre_distance(self.values))
        dimension = self.fixture.layout.sketchDimensions[0]
        self.assertAlmostEqual(evaluate(dimension.parameter.expression, {}), centre_distance(self.values))
        self.sources['adjustment'] = 'Belt_Adjustment'
        self.apply()
        self.assertIn('Belt_Adjustment', dimension.parameter.expression)
        self.assertEqual(len(self.fixture.layout.sketchDimensions), 1)

    def test_projected_and_fixed_lines_do_not_gain_dimensions(self):
        f = self.fixture
        f.line.isReference = True
        with self.assertRaisesRegex(ValueError, 'projected/reference'):
            self.apply()
        f.line.isReference = False
        f.line.isFixed = True
        with self.assertRaisesRegex(ValueError, 'fixed'):
            self.apply()
        self.assertEqual(len(f.layout.sketchDimensions), 0)

    def test_distance_line_ownership_is_not_silently_overwritten(self):
        f = self.fixture
        f.line.attributes.add(self.backend.DISTANCE_GROUP, 'definition', 'existing')
        with self.assertRaisesRegex(ValueError, 'already controlled'):
            self.apply()
        self.assertEqual(len(f.layout.sketchDimensions), 0)

    def command_module(self):
        api = self.fixture.backend.adsk
        for name in ('CommandEventHandler', 'CommandCreatedEventHandler', 'SelectionEventHandler',
                     'InputChangedEventHandler', 'ValidateInputsEventHandler'):
            setattr(api.core, name, type(name, (), {}))
        spec = importlib.util.spec_from_file_location('SketchedGears._length_command_under_test',
            Path(__file__).resolve().parents[1]/'SketchedGears'/'length_command.py')
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'adsk': api, 'adsk.core': api.core, 'adsk.fusion': api.fusion,
                                     'SketchedGears.length_backend': self.backend,
                                     'SketchedGears.distance_backend': self.fixture.backend}):
            spec.loader.exec_module(module)
        return module

    def test_command_is_inserted_after_timing_belt(self):
        module = self.command_module()
        placements = []
        definition = NS(commandCreated=NS(add=lambda handler: None))
        ui = NS(commandDefinitions=NS(itemById=lambda key: None,
            addButtonDefinition=lambda key, label, tip: definition))
        panel = NS(controls=NS(itemById=lambda key: object() if key == module.BELT_ID else None,
            addCommand=lambda *args: placements.append(args)))
        module.register(ui, panel)
        self.assertEqual(placements, [(definition, module.BELT_ID, False)])

    def test_existing_bottom_control_is_relocated_after_belt(self):
        module = self.command_module()
        order = ['Cogwheel', 'Rack', module.BELT_ID, 'Pulley', 'Internal', 'Editor', module.COMMAND_ID]
        definition = NS(commandCreated=NS(add=lambda handler: None))
        def lookup(key):
            return NS(deleteMe=lambda: order.remove(key)) if key in order else None
        def add(definition, anchor, before):
            order.insert(order.index(anchor)+(0 if before else 1), module.COMMAND_ID)
        panel = NS(controls=NS(itemById=lookup, addCommand=add))
        ui = NS(commandDefinitions=NS(itemById=lambda key: definition))
        module.register(ui, panel)
        self.assertEqual(order, ['Cogwheel', 'Rack', module.BELT_ID, module.COMMAND_ID,
                                 'Pulley', 'Internal', 'Editor'])

    def test_dialog_only_changes_model_on_execute_and_writes_direct_formula(self):
        module = self.command_module()
        events = {name: [] for name in ('activate', 'preSelect', 'inputChanged',
                                      'validateInputs', 'execute', 'destroy')}
        line = self.fixture.line
        selection = NS(selectionCount=1, addSelectionFilter=lambda value: None,
            setSelectionLimits=lambda a, b: None, selection=lambda i: NS(entity=line))
        def value_input(key, label, unit, value):
            return NS(name=label, expression=value, isValidExpression=True)
        inputs = NS(addSelectionInput=lambda *args: selection, addValueInput=value_input,
            addTextBoxCommandInput=lambda *args: NS(text=args[2]))
        command = NS(commandInputs=inputs, setDialogInitialSize=lambda *args: None,
            **{name: NS(add=handlers.append) for name, handlers in events.items()})
        self.fixture.design.unitsManager.isValidExpression = lambda expr, unit: True
        self.fixture.design.unitsManager.evaluateExpression = lambda expr, unit: evaluate(expr, {})
        module.adsk.fusion.SketchLine = NS(cast=lambda entity: entity if entity is line else None)
        session = module.Session(command, self.fixture.layout, self.fixture.design, None)
        session.entries['belt_teeth'].expression = '55'
        session.entries['adjustment'].expression = '-0.5 mm'
        self.assertTrue(session.validate())
        self.assertEqual(len(self.fixture.layout.sketchDimensions), 0)
        events['execute'][0].notify(NS())
        self.assertEqual(len(self.fixture.layout.sketchDimensions), 1)
        self.assertAlmostEqual(evaluate(self.fixture.layout.sketchDimensions[0].parameter.expression, {}),
            centre_distance((.5, 55, 12, 24, -.05)))
