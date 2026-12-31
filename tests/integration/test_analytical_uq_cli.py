import json
import subprocess
import sys
import unittest
from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "skills/verification-validation/uncertainty-quantification/scripts/analytical_uq.py"
)


class TestAnalyticalUqCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
        )

    def test_pure_interaction(self):
        run = self.run_cli("--a", "0", "--b", "0", "--d", "-3", "--json")
        self.assertEqual(run.returncode, 0, run.stderr)
        payload = json.loads(run.stdout)
        self.assertEqual(payload["inputs"], {"a": 0, "b": 0, "c": 0, "d": -3})
        self.assertEqual(payload["results"]["variance"], 1)
        self.assertEqual(payload["results"]["sobol"]["interaction_xy"], 1)
        self.assertIsInstance(payload["notes"], list)

    def test_constant_response_explained(self):
        run = self.run_cli("--a", "0", "--b", "0")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("undefined", run.stdout)

    def test_invalid_coefficient(self):
        run = self.run_cli("--a", "nan", "--b", "2", "--json")
        self.assertEqual(run.returncode, 2)
        self.assertIn("finite", json.loads(run.stdout)["error"])
        self.assertIn("finite", run.stderr)

    def test_custom_inputs(self):
        run = self.run_cli("--a", "0", "--b", "0", "--d", "1",
                           "--x-normal", "200", "10", "--y-uniform", "0.001", "0.003", "--json")
        self.assertEqual(run.returncode, 0, run.stderr)
        payload = json.loads(run.stdout)
        self.assertEqual(payload["inputs"]["x_normal"], [200, 10])
        self.assertEqual(payload["inputs"]["y_uniform"], [0.001, 0.003])
        self.assertAlmostEqual(payload["results"]["mean"], 0.4)
        self.assertAlmostEqual(payload["results"]["variance"], 413 / 30000)

    def test_ishigami_comparison(self):
        run = self.run_cli("--model", "ishigami", "--estimate", "first_3=-0.02",
                           "--estimate", "total_3=0.25", "--atol", "0.01", "--json")
        self.assertEqual(run.returncode, 0, run.stderr)
        payload = json.loads(run.stdout)
        self.assertEqual(payload["inputs"]["a"], 7)
        self.assertEqual(payload["inputs"]["b"], 0.1)
        comparison = payload["results"]["comparison"]
        self.assertFalse(comparison["first_3"]["within_tolerance"])
        self.assertAlmostEqual(comparison["first_3"]["absolute_error"], 0.02)
        self.assertTrue(comparison["total_3"]["within_tolerance"])
        self.assertAlmostEqual(comparison["total_3"]["exact"], 0.2436836640621477)

    def test_sobol_g_text(self):
        run = self.run_cli("--model", "sobol-g", "--g-params", "0", "1", "4",
                           "--estimate", "total_2=0.24", "--atol", "0.01")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("first_3:", run.stdout)
        self.assertIn("total_2 estimate: 0.24", run.stdout)
        self.assertIn("within tolerance", run.stdout)

    def test_invalid_inputs(self):
        base = ("--a", "1", "--b", "2")
        for args in [
            ("--a", "1"), (*base, "--x-normal", "0", "0"), (*base, "--y-uniform", "2", "1"),
            (*base, "--x-normal", "0", "1", "--x-uniform", "0", "1"),
            (*base, "--estimate", "first_x=nan"), (*base, "--estimate", "first_x=0\n"),
            (*base, "--estimate", "first_x=0", "--estimate", "first_x=0.1"),
            (*base, "--atol", "0.01"), (*base, "--estimate", "total_1=0.7"),
            ("--a", "0", "--b", "0", "--estimate", "total_y=0"),
            ("--model", "ishigami", "--d", "0"), ("--model", "ishigami", "--x-uniform", "0", "1"),
            ("--model", "sobol-g"), ("--model", "sobol-g", "--g-params", "-1"),
            ("--model", "sobol-g", "--g-params", "0", "--a", "1"),
        ]:
            with self.subTest(args=args):
                run = self.run_cli(*args, "--json")
                self.assertEqual(run.returncode, 2)
                self.assertTrue(run.stderr)
                self.assertNotIn("Traceback", run.stderr)
