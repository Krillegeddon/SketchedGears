import unittest

from SketchedGears.geometry import build_tooth, InlineExpressions, INPUT_KEYS
from SketchedGears.naming import validate_gear_name, next_gear_name


class NamingTests(unittest.TestCase):
    def test_custom_name_is_used_in_input_parameters_and_formulas(self):
        name = validate_gear_name(" RockerGear ")
        tooth = build_tooth(10,.4,.015,prefix=name)
        inputs = [tooth.name(key) for key in INPUT_KEYS]
        self.assertEqual(inputs, ["RockerGear_teeth", "RockerGear_module", "RockerGear_fillet",
                                  "RockerGear_pressure_angle", "RockerGear_backlash"])
        formula = InlineExpressions(tooth.parameters,inputs).expression(tooth.name("P1_x"))
        self.assertIn("RockerGear_teeth",formula)
        self.assertIn("RockerGear_module",formula)
        self.assertNotIn("RockerGear_pitch",formula)
        self.assertNotIn("GS01",formula)

    def test_names_must_be_parameter_safe(self):
        for name in ("", " ", "12Gear", "Rocker Gear", "Rocker-Gear", "Kugghjulå", "G"*65):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_gear_name(name)
        self.assertEqual(validate_gear_name("RockerGear_2"),"RockerGear_2")

    def test_existing_namespace_is_not_overwritten(self):
        for existing in ("RockerGear_teeth", "rockergear_pitch", "RockerGear_old_calculation"):
            with self.subTest(existing=existing), self.assertRaisesRegex(ValueError,"already in use"):
                validate_gear_name("RockerGear",[existing])
        self.assertEqual(validate_gear_name("RockerGear",["RockerGear2_teeth"]),"RockerGear")

    def test_default_names_skip_existing_legacy_and_input_parameters(self):
        self.assertEqual(next_gear_name([]),"GS0001")
        self.assertEqual(next_gear_name(iter(["GS0001_teeth","gs0002_old_helper","RockerGear_pitch"])),"GS0003")


if __name__ == "__main__":
    unittest.main()
