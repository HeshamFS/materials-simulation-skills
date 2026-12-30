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
