"""Regression tests for eval harness, CLI explain, exit codes, and edge-case guards."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit._utils import load_module

ROOT = Path(__file__).resolve().parents[2]


def test_run_quality_eval_only_accepts_string_eval_ids(tmp_path):
    script = ROOT / "skills" / "meta" / "skill-evaluator" / "scripts" / "run_quality_eval.py"
    skill_dir = ROOT / "skills" / "simulation-workflow" / "md-analysis-planner"
    ws = tmp_path / "ws"
    proc = subprocess.run(
        [
            sys.executable,
            str(script),
            "--skill",
            str(skill_dir),
            "--agent",
            "claude-code",
            "--workspace",
            str(ws),
            "--only",
            "vacf_missing_velocities",
            "--dry-run",
            "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["summary"]["evals"] == ["vacf_missing_velocities"]
    assert payload["summary"]["runs"] == 2


def test_generate_review_handles_null_pass_rate():
    viewer = load_module(
        "generate_review_null_test",
        "skills/meta/skill-evaluator/eval-viewer/generate_review.py",
    )
    benchmark = {
        "metadata": {"skill_name": "demo", "agent": "claude-code", "evals_run": [1]},
        "runs": [
            {
                "eval_id": 1,
                "configuration": "with_skill",
                "result": {"pass_rate": None, "passed": 0, "failed": 0, "total": 0},
                "expectations": [],
            }
        ],
        "run_summary": {"with_skill": {"pass_rate": {"mean": None, "stddev": None}}, "delta": {}},
        "notes": [],
    }
    html = viewer.render(benchmark)
    assert "unknown" in html


def test_fair_packager_rejects_directory_path(tmp_path):
    mod = load_module(
        "fair_packager_dir_test",
        "skills/data-management/fair-simulation-packager/scripts/fair_packager.py",
    )
    with pytest.raises(ValueError, match="directory"):
        mod.file_record(str(tmp_path))


def test_report_generator_filters_bool_and_nonfinite():
    mod = load_module(
        "report_generator_filter_test",
        "skills/simulation-workflow/post-processing/scripts/report_generator.py",
    )
    cleaned = mod.flatten_list([1.0, True, False, float("nan"), float("inf"), 2.5])
    assert cleaned == [1.0, 2.5]


def test_performance_profiling_returns_exit_2_on_missing_file():
    script = ROOT / "skills" / "simulation-workflow" / "performance-profiling" / "scripts" / "timing_analyzer.py"
    proc = subprocess.run(
        [sys.executable, str(script), "--log", "does_not_exist_12345.log", "--json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "error" in json.loads(proc.stdout)


def test_mss_explain_subcommand():
    cfl_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "materials_simulation_skills.cli",
            "run",
            "numerical-stability",
            "cfl_checker",
            "--",
            "--dx",
            "0.01",
            "--dt",
            "0.001",
            "--velocity",
            "2.0",
            "--json",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert cfl_proc.returncode == 0, cfl_proc.stderr
    exp_proc = subprocess.run(
        [sys.executable, "-m", "materials_simulation_skills.cli", "explain", "--tool", "cfl_checker"],
        cwd=ROOT,
        input=cfl_proc.stdout,
        capture_output=True,
        text=True,
        check=False,
    )
    assert exp_proc.returncode == 0, exp_proc.stderr
    out = json.loads(exp_proc.stdout)
    assert out["decision"] is True
    assert out["model_prose_used"] is False
