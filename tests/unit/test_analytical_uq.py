import math
import unittest
from decimal import Decimal
from itertools import product
from statistics import mean, pvariance

import numpy as np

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

    def test_invalid_coefficients(self):
        for name in ("a", "b", "c", "d"):
            for value in (math.inf, -math.inf, math.nan, True, False):
                coefficients = {"a": 1, "b": 2, name: value}
                with self.subTest(name=name, value=value), self.assertRaisesRegex(ValueError, "finite"):
                    uq.compute(**coefficients)

    def test_input_laws(self):
        # A shift moves the entire X effect into the interaction if a + d E[Y] = 0.
        result = uq.compute(-6, 0, d=2, y_normal=(3, 1))
        self.assertEqual(result["sobol"]["interaction_xy"], 1)
        self.assertEqual(result["sobol"]["first_x"], 0)
        for options in (
            {"x_normal": (1, 0)}, {"y_normal": (1, -1)}, {"y_normal": (math.nan, 1)},
            {"x_uniform": (1, 1)}, {"y_uniform": (2, 1)}, {"x_uniform": (1, math.inf)},
            {"x_uniform": (False, 1)}, {"x_normal": (0, True)}, {"x_normal": (1,)},
            {"x_uniform": (1, 2), "x_normal": (1, 2)},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                uq.compute(1, 2, **options)

    def test_extreme_scales(self):
        # Neither squaring the range nor forming high - low fits a float.
        result = uq.compute(1e-308, 0, x_uniform=(-1e308, 1e308))
        self.assertAlmostEqual(result["variance"], 1 / 3)
        with self.assertRaisesRegex(ValueError, "Mean"):
            uq.compute(1e308, 0, x_normal=(2, 1e-308))
        with self.assertRaisesRegex(ValueError, "Variance"):
            uq.compute_ishigami(b=1e308)
        with self.assertRaisesRegex(ValueError, "Variance"):
            uq.compute_sobol_g([1e300])
        with self.assertRaisesRegex(ValueError, "Variance"):
            uq.compute_sobol_g([0] * 3000)

    def test_centering_keeps_exact_coefficients(self):
        # Rounding a to float before subtracting E[Y] loses the entire main effect.
        for a in (2**53 + 1, Decimal(2**53 + 1)):
            result = uq.compute(a, 0, d=-1, y_normal=(2**53, 1))
            self.assertEqual(result["sobol"]["first_x"], 0.5)
            self.assertEqual(result["sobol"]["interaction_xy"], 0.5)

    def test_sobol_g_weak_and_many_inputs(self):
        result = uq.compute_sobol_g([1e150])
        self.assertTrue(math.isclose(result["variance"], 1e-300 / 3))
        self.assertEqual(result["sobol"], {"first_1": 1, "total_1": 1})
        result = uq.compute_sobol_g([9] * 100)
        self.assertEqual(len(result["sobol"]), 200)
        self.assertAlmostEqual(result["variance"], math.expm1(100 * math.log1p(1 / 300)))
        self.assertEqual(result["sobol"]["first_1"], result["sobol"]["first_100"])

    def test_benchmark_parameters(self):
        for params in ([], [True], [0, -1], [math.inf], [math.nan], "01"):
            with self.subTest(params=params), self.assertRaises(ValueError):
                uq.compute_sobol_g(params)
        for invalid in (False, math.inf, math.nan, "1"):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                uq.compute_ishigami(b=invalid)

    def test_comparison(self):
        exact = uq.compute_ishigami()["sobol"]
        row = uq.compare_sobol(exact, {"first_3": -0.01})["first_3"]
        self.assertEqual(row, {"estimate": -0.01, "exact": 0.0, "absolute_error": 0.01})
        self.assertTrue(uq.compare_sobol(exact, {"first_3": -0.01}, 0.01)["first_3"]["within_tolerance"])
        for estimates, atol in (({}, 0), ({"first_4": 0}, 0), ({"total_2": False}, 1),
                                ({"first_1": math.nan}, 0), ({"first_3": 0}, -1),
                                ({"first_3": 0}, True), ({"first_3": 0}, math.inf)):
            with self.subTest(estimates=estimates, atol=atol), self.assertRaises(ValueError):
                uq.compare_sobol(exact, estimates, atol)


class TestUqQuadrature(unittest.TestCase):
    """Integrate the defining functions and conditional means, independently of the formulas."""

    def check_model(self, result, model, rules, labels):
        points, weights = zip(*rules)
        values = model(*np.meshgrid(*points, indexing="ij"))
        mass = np.prod(np.meshgrid(*weights, indexing="ij"), axis=0)
        mean = np.sum(mass * values)
        centered = values - mean
        variance = np.sum(mass * centered**2)
        self.assertAlmostEqual(result["mean"], mean, places=11)
        self.assertAlmostEqual(result["variance"], variance, places=11)

        def explained(axes):
            # Integrate out these axes, then measure the remaining variance.
            marginal = mass.sum(axis=axes)
            conditional = (mass * centered).sum(axis=axes) / marginal
            return np.sum(marginal * conditional**2) / variance

        for i, label in enumerate(labels):
            other = tuple(j for j in range(len(labels)) if j != i)
            self.assertAlmostEqual(result["sobol"][f"first_{label}"], explained(other), places=11)
            self.assertAlmostEqual(result["sobol"][f"total_{label}"], 1 - explained(i), places=11)

    def test_elastic_stress(self):
        # E in GPa and dimensionless strain. Gaussian and uniform rules integrate
        # both the response and its square exactly with two nodes per axis.
        z, w = np.polynomial.hermite_e.hermegauss(2)
        u, v = np.polynomial.legendre.leggauss(2)
        result = uq.compute(0, 0, d=1, x_normal=(200, 10), y_uniform=(0.001, 0.003))
        self.check_model(result, lambda e, strain: e * strain,
                         [(200 + 10*z, w / math.sqrt(2 * math.pi)), (0.002 + 0.001*u, v / 2)], "xy")
        self.assertAlmostEqual(result["sobol"]["interaction_xy"], 1 / 413)

    def test_ishigami(self):
        u, w = np.polynomial.legendre.leggauss(24)
        for a, b in ((7, 0.1), (-3, -0.05)):
            result = uq.compute_ishigami(a, b)
            self.check_model(result, lambda x, y, z: np.sin(x) + a*np.sin(y)**2 + b*z**4*np.sin(x),
                             [(math.pi*u, w / 2)] * 3, "123")
            self.assertEqual(result["sobol"]["first_3"], 0)
            self.assertAlmostEqual(result["sobol"]["interaction_1_3"], result["sobol"]["total_3"])

    def test_sobol_g(self):
        # Split each axis at 1/2 to integrate the kink in abs(4*x - 2).
        u, w = np.polynomial.legendre.leggauss(2)
        rule = (np.r_[u + 1, u + 3] / 4, np.r_[w, w] / 4)
        params = [0, 1, 4.5, 9]

        def model(*xs):
            return math.prod((np.abs(4*x - 2) + a) / (1 + a) for x, a in zip(xs, params))

        self.check_model(uq.compute_sobol_g(params), model, [rule] * 4, "1234")
