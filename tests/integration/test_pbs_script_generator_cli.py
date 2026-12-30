import json
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "skills/hpc-deployment/pbs-job-script-generator/scripts/pbs_script_generator.py"
)


@pytest.mark.parametrize("place", [None, "scatter"])
def test_pbs_cli_equivalent_text_and_json(place):
    args = [
        sys.executable, str(SCRIPT), "--job-name", "hybrid", "--time", "25:00:00",
        "--nodes", "2", "--ntasks-per-node", "4", "--cpus-per-task", "8", "--mem-gb", "32",
    ]
    if place is not None:
        args.extend(["--place", place])
    result = subprocess.run(args, text=True, capture_output=True, check=True)
    structured = subprocess.run([*args, "--json"], text=True, capture_output=True, check=True)
    payload = json.loads(structured.stdout)
    assert set(payload) == {"inputs", "results", "notes"}
    assert payload["inputs"] == {
        "job_name": "hybrid",
        "walltime": "25:00:00",
        "nodes": 2,
        "ntasks_per_node": 4,
        "cpus_per_task": 8,
        "mem_gb": 32,
        "queue": None,
        "account": None,
        "place": place,
    }
    output = payload["results"]
    if place is None:
        assert not any("place=" in directive for directive in output["directives"])
        assert any("same host" in note and "--place scatter:exclhost" in note for note in payload["notes"])
    else:
        assert "#PBS -l place=scatter" in output["directives"]
        assert payload["notes"] == []
    assert result.stdout == output["header"]
    assert "#PBS -l select=2:ncpus=32:mpiprocs=4:ompthreads=8:mem=32gb" in output["directives"]
    assert "#PBS -l walltime=25:00:00" in output["directives"]


@pytest.mark.parametrize("queue", ["compute", "debug-scaling-gpu"])
def test_pbs_cli_destination_and_account(queue):
    destination = queue + "@pbs-1.example.org"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--job-name", "run", "--time", "00:10:00",
         "--queue", destination, "--account", "P_10.gpu-2", "--json"],
        text=True, capture_output=True, check=True,
    )
    payload = json.loads(result.stdout)
    assert payload["inputs"]["queue"] == destination
    assert payload["inputs"]["account"] == "P_10.gpu-2"
    assert f"#PBS -q {destination}" in payload["results"]["directives"]
    assert "#PBS -A P_10.gpu-2" in payload["results"]["directives"]
    assert any("15" in note for note in payload["notes"]) == (len(queue) > 15)


def test_pbs_cli_invalid_memory_returns_usage_error():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--job-name", "run", "--time", "00:10:00", "--mem-gb", "0"],
        text=True,
        capture_output=True,
    )
    assert result.returncode == 2
    assert "mem-gb must be a positive integer" in result.stderr
    assert not result.stdout


def test_pbs_cli_notes_classic_job_name_limit():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--job-name", "a" * 16, "--time", "1:00:00", "--json"],
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    assert len(payload["notes"]) == 1
    assert "15" in payload["notes"][0]
    assert payload["inputs"]["nodes"] == 1
    assert payload["inputs"]["mem_gb"] is None
