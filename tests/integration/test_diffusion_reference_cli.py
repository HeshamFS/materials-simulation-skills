import json
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPT = (Path(__file__).resolve().parents[2] / "skills" / "verification-validation"
          / "benchmark-and-mms-planner" / "scripts" / "diffusion_reference.py")


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def test_json_includes_defaults_and_signed_flux():
    proc = run("--case", "variable-2d", "--x", "0", "--y", "1", "--json")
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["inputs"] == {"case": "variable-2d", "x": 0, "y": 1, "time": 0, "alpha0": 1}
    assert data["results"]["outward_flux"] == {"x_min": 3, "y_max": -18}
    assert "flux = -alpha grad u" in data["notes"]


@pytest.mark.parametrize("args", [
    ("--case", "decay-1d", "--x", "NaN"),
    ("--case", "variable-2d", "--x", "0"),
    ("--case", "decay-1d", "--x", "not-a-number"),
    ("--case", "decay-1d", "--x", "0", "--time", "-5"),
])
def test_bad_input_has_machine_readable_error_and_exit_two(args):
    proc = run(*args, "--json")
    assert proc.returncode == 2
    assert json.loads(proc.stdout)["error"]


def test_human_readable_output():
    proc = run("--case", "decay-1d", "--x", "0.5")
    assert proc.returncode == 0
    assert "u: 1.0" in proc.stdout
    assert "source: 0.0" in proc.stdout
