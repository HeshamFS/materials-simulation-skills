import json
import subprocess
import sys
from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "skills/hpc-deployment/lsf-job-script-generator/scripts/lsf_script_generator.py"
)


def test_lsf_cli_equivalent_text_and_json():
    args = [
        sys.executable, str(SCRIPT), "--job-name", "hybrid", "--time", "25:05:00",
        "--nodes", "2", "--ntasks-per-node", "4", "--cpus-per-task", "8",
        "--queue", "batch", "--project", "P123",
    ]
    plain = subprocess.run(args, text=True, capture_output=True, check=True)
    structured = subprocess.run([*args, "--json"], text=True, capture_output=True, check=True)
    payload = json.loads(structured.stdout)
    assert set(payload) == {"inputs", "results", "notes"}
    assert any("normalization" in note for note in payload["notes"])
    assert any("OMP_NUM_THREADS" in note for note in payload["notes"])
    assert payload["inputs"] == {
        "job_name": "hybrid", "walltime": "25:05:00", "nodes": 2, "ntasks_per_node": 4,
        "cpus_per_task": 8, "queue": "batch", "project": "P123",
    }
    output = payload["results"]
    assert plain.stdout == output["header"] == "\n".join(["#!/bin/bash", *output["directives"], ""])
    assert "#BSUB -n 8" in output["directives"]
    assert '#BSUB -R "span[ptile=4] affinity[core(8)]"' in output["directives"]
    assert output["directives"][-2:] == ["#BSUB -q batch", "#BSUB -P P123"]


def test_lsf_cli_defaults():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--job-name", "run", "--time", "1:00:00", "--json"],
        text=True, capture_output=True, check=True,
    )
    payload = json.loads(result.stdout)
    assert len(payload["notes"]) == 1
    assert "normalization" in payload["notes"][0]
    inputs = payload["inputs"]
    assert inputs["nodes"] == inputs["ntasks_per_node"] == inputs["cpus_per_task"] == 1
    assert inputs["queue"] is None
    assert inputs["project"] is None


def test_lsf_cli_rejects_nonzero_seconds_without_emitting_a_header():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--job-name", "run", "--time", "01:05:01", "--json"],
        text=True, capture_output=True,
    )
    assert result.returncode == 2
    assert "error:" in result.stderr
    assert not result.stdout
