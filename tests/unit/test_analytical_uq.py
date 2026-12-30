import math
import unittest
from itertools import product
from statistics import mean, pvariance

from tests.unit._utils import load_module


uq = load_module(
    "analytical_uq",
    "skills/verification-validation/uncertainty-quantification/scripts/analytical_uq.py",
)


class TestAnalyticalUq(unittest.TestCase):
    def test_interacting_model(self):
        result = uq.compute(a=1, b=-2, c=5, d=3)
        # Two-point Gauss-Legendre quadrature integrates Z and Z^2 exactly.
        points = (-1 / math.sqrt(3), 1 / math.sqrt(3))
        values = [5 + x - 2 * y + 3 * x * y for x, y in product(points, repeat=2)]
        self.assertAlmostEqual(result["mean"], mean(values))
        self.assertAlmostEqual(result["variance"], pvariance(values))
        self.assertEqual(result["sobol"], {
            "first_x": 1 / 8,
            "first_y": 1 / 2,
            "interaction_xy": 3 / 8,
            "total_x": 1 / 2,
            "total_y": 7 / 8,
        })

    def test_additive_model(self):
        result = uq.compute(a=3, b=4)
        self.assertAlmostEqual(result["variance"], 25 / 3)
        self.assertEqual(result["sobol"]["interaction_xy"], 0)
        self.assertEqual(result["sobol"]["total_x"], 9 / 25)
        self.assertEqual(result["sobol"]["total_y"], 16 / 25)

    def test_constant_response_has_no_indices(self):
        self.assertEqual(uq.compute(0, 0, c=-2), {"mean": -2, "variance": 0, "sobol": None})

    def test_finite_variance_with_large_coefficient(self):
        result = uq.compute(2e154, 0)
        self.assertTrue(math.isclose(result["variance"], 1.3333333333333333e308))
        self.assertEqual(result["sobol"]["first_x"], 1)

    def test_unrepresentable_variance(self):
        for a in (1e300, 1e-300):
            with self.subTest(a=a), self.assertRaisesRegex(ValueError, "Variance"):
                uq.compute(a, 0)

    def test_nonfinite_coefficients(self):
        for name in ("a", "b", "c", "d"):
            for value in (math.inf, -math.inf, math.nan):
                coefficients = {"a": 1, "b": 2, name: value}
                with self.subTest(name=name, value=value), self.assertRaisesRegex(ValueError, "finite"):
                    uq.compute(**coefficients)
