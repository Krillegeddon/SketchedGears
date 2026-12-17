"""Verify the actual persisted formulas after removing calculation parameters."""

import math
import re
import unittest

from SketchedGears.geometry import build_tooth, InlineExpressions, INPUT_KEYS, FIT_POINTS, Parameter, substitute_identifiers


def evaluate(expression, values):
    local = re.sub(r"(\d+(?:\.\d+)?)\s+(cm|mm|rad|deg)\b", r"(\1 * \2)", expression)
    functions = {name: getattr(math, name) for name in ("sin", "cos", "tan", "acos", "atan", "sqrt")}
    functions.update(PI=math.pi, cm=1, mm=.1, rad=1, deg=math.pi/180, min=min, max=max, abs=abs)
    return eval(local.replace(";", ","), {"__builtins__": {}}, functions | values)


class InlineExpressionTests(unittest.TestCase):
    def test_pitch_circle_formula_remains_derived_when_module_or_teeth_change(self):
        tooth = build_tooth(10,.1,.004,"RockerGear")
        compiler = InlineExpressions(tooth.parameters,[tooth.name(key) for key in INPUT_KEYS])
        expression = compiler.expression(tooth.name("pitch"))
        self.assertNotIn("RockerGear_pitch",expression)
        for teeth,module in ((10,.1),(15,.1),(15,.2)):
            self.assertAlmostEqual(evaluate(expression,{"RockerGear_teeth":teeth,"RockerGear_module":module}),teeth*module)

    def formulas(self):
        """Mimic fusion_backend: dimensions in creation order, each bound once."""
        tooth = build_tooth(10, .4, .015, "GS0001")
        inputs = [tooth.name(key) for key in INPUT_KEYS]
        compiler = InlineExpressions(tooth.parameters, inputs)
        names = []
        for key in ("S", *FIT_POINTS, "Q", "R", "L"):
            names.extend(tooth.left[key])
        names += [tooth.left["X"][0], tooth.name("handle_length"), *tooth.left["Qinhalf"]]
        formulas = []
        for side in ("left", "right"):
            for name in names:
                formula = compiler.expression(name)
                model_name = "d" + str(len(formulas) + 1)
                formulas.append((name, model_name, formula))
                if name not in compiler.references:
                    compiler.bind(name, model_name)
        return tooth, formulas

    def test_right_flank_reuses_left_flank_dimensions(self):
        tooth, formulas = self.formulas()
        half = len(formulas)//2
        for (name, left, _), (same, _, formula) in zip(formulas[:half], formulas[half:]):
            self.assertEqual(name, same)
            self.assertEqual(formula, left)

    def test_formulas_recompute_after_input_changes_without_regeneration(self):
        initial, formulas = self.formulas()
        # Reuse the SAME formulas at every value. No recompute callbacks or
        # regenerating formula strings to bake in the new input values.
        for z, module, fillet, degrees, backlash in ((8,.1,.004,14.5,.005), (10,.1,.015,20,.01), (15,.2,.03,25,.02),
                                  (40,.1,.004,30,.005), (42,.1,.004,20,0), (60,.1,.038,20,0),
                                  (128,.1,.004,14.5,.002)):
            angle = math.radians(degrees)
            expected = build_tooth(z, module, fillet, initial.prefix, pressure_angle=angle, backlash=backlash)
            values = {initial.name(key): value for key, value in zip(INPUT_KEYS, (z,module,fillet,angle,backlash))}
            for coordinate, model_name, formula in formulas:
                actual = evaluate(formula, values)
                self.assertAlmostEqual(actual, expected.values[coordinate], places=11)
                values[model_name] = actual

    def test_only_inputs_and_existing_model_dimensions_are_referenced(self):
        tooth, formulas = self.formulas()
        permitted = {tooth.name(key) for key in INPUT_KEYS}
        for _, model_name, formula in formulas:
            references = set(re.findall(r"\b(?:GS0001_\w+|d\d+)\b", formula))
            self.assertTrue(references <= permitted, references - permitted)
            self.assertLess(len(formula), 10000)  # Prevent exponential expression growth.
            permitted.add(model_name)

    def test_existing_coordinate_reference_can_be_expanded_without_self_reference(self):
        parameters = [Parameter("pitch", "cm", "4 cm"),
                      Parameter("radius", "cm", "pitch/2"),
                      Parameter("x", "cm", "radius*cos(45 deg)")]
        compiler = InlineExpressions(parameters, ["pitch"])
        compiler.bind("x", "d9")
        self.assertEqual(compiler.expression("x"), "d9")
        formula = compiler.expression("x", expand_self=True)
        self.assertNotIn("d9", formula)
        self.assertAlmostEqual(evaluate(formula, {"pitch": 4}), math.sqrt(2))

    def test_identifiers_are_not_replaced_as_substrings(self):
        compiler = InlineExpressions([Parameter("a", "", "2"),
                                      Parameter("aa", "", "a+3"),
                                      Parameter("b", "", "aa*a")], ["a"])
        self.assertEqual(evaluate(compiler.expression("b"), {"a": 2}), 10)

    def test_circular_calculation_is_rejected(self):
        compiler = InlineExpressions([Parameter("a", "", "b+1"), Parameter("b", "", "a+1")], [])
        with self.assertRaisesRegex(ValueError, "Circular"):
            compiler.expression("a")

    def test_text_literals_in_external_expressions_are_not_rewritten(self):
        expression = "if(label == 'old_helper'; old_helper; 2 mm)"
        rewritten = substitute_identifiers(expression, lambda name: "(pitch/2)" if name == "old_helper" else name)
        self.assertEqual(rewritten, "if(label == 'old_helper'; (pitch/2); 2 mm)")


if __name__ == "__main__":
    unittest.main()
