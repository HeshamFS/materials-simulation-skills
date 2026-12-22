"""Regression tests for the repository-wide script audit (2026-12).

Each test reproduces one confirmed defect: a wrong number, a wrong verdict, or a
crash on bad input. They are grouped by skill.
"""

import csv
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from tests.unit._utils import load_module

ROOT = Path(__file__).resolve().parents[2]
NUM = "skills/core-numerical"
FLOW = "skills/simulation-workflow"
POST = f"{FLOW}/post-processing/scripts"
ORCH = f"{FLOW}/simulation-orchestrator/scripts"
VALID = f"{FLOW}/simulation-validator/scripts"
PERF = f"{FLOW}/performance-profiling/scripts"
OPT = f"{FLOW}/parameter-optimization/scripts"
ONTO = "skills/ontology"
SLURM = "skills/hpc-deployment/slurm-job-script-generator/scripts/slurm_script_generator.py"


def mod(path):
    return load_module(Path(path).stem + "_audit", path if path.endswith(".py") else path + ".py")


def cli(path, *args, cwd=None):
    """Run a script; return (exit code, parsed stdout or None, stderr)."""
    proc = subprocess.run(
        [sys.executable, str(ROOT / path), *map(str, args)],
        capture_output=True, text=True, cwd=cwd, timeout=120,
    )
    assert "Traceback" not in proc.stderr, proc.stderr

    def reject(token):
        raise AssertionError(f"non-finite number in JSON output: {token}")

    out = None
    if proc.returncode == 0 and "--json" in args:
        out = json.loads(proc.stdout, parse_constant=reject)
    return proc.returncode, out, proc.stderr


def dump(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


# --------------------------------------------------------------- time-stepping


def test_output_schedule_keeps_nanosecond_intervals():
    result = mod(f"{NUM}/time-stepping/scripts/output_schedule").schedule_outputs(0.0, 1e-9, 3e-10, 100)
    assert result["output_times"] == pytest.approx([0.0, 3e-10, 6e-10, 9e-10], rel=1e-12)


def test_output_schedule_never_passes_t_end_for_long_runs():
    result = mod(f"{NUM}/time-stepping/scripts/output_schedule").schedule_outputs(0.0, 1e9, 3e8, 100)
    assert result["output_times"][-1] == pytest.approx(9e8)


@pytest.mark.parametrize("t0,t1,dt,count", [(0.0, 0.3, 0.1, 4), (1e6, 1e6 + 1.0, 0.1, 11), (0.0, 1e5, 0.1, 1_000_001)])
def test_output_schedule_still_includes_an_exact_endpoint(t0, t1, dt, count):
    result = mod(f"{NUM}/time-stepping/scripts/output_schedule").schedule_outputs(t0, t1, dt, 2_000_000)
    assert result["count"] == count
    assert result["output_times"][-1] == t1
    assert result["truncated"] is False


def test_output_schedule_reports_truncation():
    result = mod(f"{NUM}/time-stepping/scripts/output_schedule").schedule_outputs(0.0, 10.0, 0.001, 5)
    assert result["truncated"] is True
    assert "truncated" in result["warnings"][0]


def test_checkpoint_count_is_exact_for_exact_multiples():
    result = mod(f"{NUM}/time-stepping/scripts/checkpoint_planner").compute_interval(
        run_time=0.3, checkpoint_cost=0.001, max_lost_time=0.1, mtbf=None)
    assert result["checkpoints"] == 3


# ------------------------------------------------------- numerical-integration


@pytest.mark.parametrize("prev", [0.5, 100.0, 1e6])
def test_rejected_step_is_never_enlarged(prev):
    result = mod(f"{NUM}/numerical-integration/scripts/adaptive_step_controller").compute_step(
        dt=1.0, error_norm=1.2, order=4, accept_threshold=1.0, safety=0.9,
        min_factor=0.2, max_factor=5.0, controller="pi", prev_error=prev)
    assert result["accept"] is False
    assert result["dt_next"] < 1.0


@pytest.mark.parametrize("scheme,order", [("lie", 1), ("strang", 2)])
def test_splitting_substeps_meet_the_target_after_accumulation(scheme, order):
    result = mod(f"{NUM}/numerical-integration/scripts/splitting_error_estimator").estimate_error(
        dt=0.1, scheme=scheme, commutator_norm=1.0, target_error=1e-4)
    n = result["substeps"]
    accumulated = n * (0.1 / n) ** (order + 1)
    assert accumulated <= 1e-4 * (1 + 1e-9)
    assert result["error_estimate"] == pytest.approx(accumulated)


def test_splitting_order_matches_a_real_non_commuting_problem():
    """Lie splitting of u' = (A+B)u with n substeps has error proportional to 1/n."""
    a = np.array([[0.0, 1.0], [0.0, 0.0]])
    b = a.T
    exact = np.array([[math.cosh(0.1), math.sinh(0.1)], [math.sinh(0.1), math.cosh(0.1)]])

    def error(n):
        h = 0.1 / n
        step = (np.eye(2) + h * a) @ (np.eye(2) + h * b)  # exact exponentials: nilpotent
        return np.linalg.norm(np.linalg.matrix_power(step, n) - exact, 2)

    estimate = mod(f"{NUM}/numerical-integration/scripts/splitting_error_estimator").estimate_error
    tight = estimate(dt=0.1, scheme="lie", commutator_norm=0.5, target_error=1e-4)
    assert error(tight["substeps"]) <= 1.1e-4


def test_stiff_problems_get_no_explicit_alternatives():
    result = mod(f"{NUM}/numerical-integration/scripts/integrator_selector").select_integrator(
        stiff=True, oscillatory=False, event_detection=True, jacobian_available=True,
        implicit_allowed=True, accuracy="medium", dimension=5_000_000, low_memory=True)
    names = " ".join(result["recommended"] + result["alternatives"])
    assert "DOP853" not in names and "Low-storage RK" not in names


# ------------------------------------------------------ differentiation-schemes


@pytest.mark.parametrize("offsets,order,accuracy,scheme", [
    ([0, 1], 1, 1, "forward"),
    ([-1, 0, 1], 1, 2, "central"),
    ([-1, 0, 1], 2, 2, "central"),
    ([0, 1, 2], 2, 1, "forward"),
    ([-2, -1, 0, 1], 1, 3, "biased"),
    ([0, -1, -2], 1, 2, "backward"),
])
def test_custom_stencil_reports_its_true_accuracy(offsets, order, accuracy, scheme):
    result = mod(f"{NUM}/differentiation-schemes/scripts/stencil_generator").generate_stencil(
        order=order, accuracy=6, scheme="central", dx=0.5, offsets=offsets)
    assert (result["accuracy"], result["scheme"]) == (accuracy, scheme)
    assert result["notes"]


def test_generated_stencils_deliver_the_requested_accuracy():
    gen = mod(f"{NUM}/differentiation-schemes/scripts/stencil_generator")
    for order in range(1, 5):
        for accuracy in range(1, 7):
            for scheme in ("central", "forward", "backward"):
                if scheme == "central" and accuracy % 2:
                    continue
                offsets = gen.stencil_offsets(order, accuracy, scheme)
                assert gen.describe_offsets(offsets, order)[0] >= accuracy


@pytest.mark.parametrize("smooth,discontinuous", [(False, False), (True, False), (False, True)])
def test_even_derivatives_are_never_upwinded(smooth, discontinuous):
    result = mod(f"{NUM}/differentiation-schemes/scripts/scheme_selector").select_scheme(
        smooth=smooth, periodic=False, discontinuous=discontinuous, order=2, accuracy=2, boundary=False)
    assert not any("upwind" in s.lower() for s in result["recommended"] + result["alternatives"])


# ------------------------------------------------- linear and nonlinear solvers


@pytest.mark.parametrize("script,key", [("sparsity_stats", "symmetry"), ("scaling_equilibration", "symmetric")])
def test_rectangular_matrices_are_supported(tmp_path, script, key):
    np.save(tmp_path / "a.npy", np.ones((3, 5)))
    code, out, _ = cli(f"{NUM}/linear-solvers/scripts/{script}.py", "--matrix", tmp_path / "a.npy", "--json")
    assert code == 0
    assert out["results"][key] is False


def test_growing_residuals_are_divergence_not_stagnation():
    code, out, _ = cli(f"{NUM}/linear-solvers/scripts/convergence_diagnostics.py", "--residuals", "1,10,100", "--json")
    assert code == 0
    assert out["results"]["diverging"] is True and out["results"]["stagnation"] is False
    code, out, _ = cli(f"{NUM}/linear-solvers/scripts/convergence_diagnostics.py", "--residuals", "1,0.1,0.1,0.1", "--json")
    assert out["results"]["diverging"] is False and out["results"]["stagnation"] is True


@pytest.mark.parametrize("size,memory", [(100, False), (100_000, False), (100, True)])
@pytest.mark.parametrize("jac,expensive", [(False, False), (True, True)])
def test_bfgs_is_not_recommended_for_general_root_finding(size, memory, jac, expensive):
    select = mod(f"{NUM}/nonlinear-solvers/scripts/solver_selector").select_solver
    common = dict(jacobian_available=jac, jacobian_expensive=expensive, problem_size=size,
                  smooth_objective=True, constraint_type="none", memory_limited=memory, high_accuracy=False)
    result = select(spd_hessian=False, problem_type="root-finding", **common)
    assert result["recommended"]
    assert not any("BFGS" in s for s in result["recommended"] + result["alternatives"])


def test_spd_gradient_system_may_use_bfgs():
    result = mod(f"{NUM}/nonlinear-solvers/scripts/solver_selector").select_solver(
        jacobian_available=False, jacobian_expensive=False, problem_size=100, spd_hessian=True,
        smooth_objective=True, constraint_type="none", memory_limited=False, high_accuracy=False)
    assert "BFGS" in result["recommended"]


def test_trust_radius_expansion_never_shrinks_it():
    step = mod(f"{NUM}/nonlinear-solvers/scripts/step_quality").evaluate_step
    assert step(1.0, 1.0, 200.0, 1.0, 200.0)["suggested_trust_radius"] == 400.0
    capped = step(1.0, 1.0, 200.0, 1.0, 200.0, max_trust_radius=200.0)
    assert (capped["trust_radius_action"], capped["suggested_trust_radius"]) == ("maintain", 200.0)


def test_residual_noise_below_tolerance_is_converged():
    analyze = mod(f"{NUM}/nonlinear-solvers/scripts/convergence_analyzer").analyze_convergence
    result = analyze([1e-14, 2e-14], tolerance=1e-10)
    assert result["converged"] is True and result["convergence_type"] != "diverged"
    monitor = mod(f"{NUM}/nonlinear-solvers/scripts/residual_monitor").monitor_residuals
    assert "diverging" not in monitor([1e-14, 2e-14, 3e-14])["patterns_detected"]


# --------------------------------------------- bad input: exit 2, no traceback


@pytest.mark.parametrize("path,args", [
    (f"{NUM}/numerical-stability/scripts/cfl_checker.py", ["--dx", "1e-300", "--dt", "1", "--diffusivity", "1"]),
    (f"{NUM}/numerical-stability/scripts/cfl_checker.py", ["--dx", "1", "--dt", "1e308", "--velocity", "1e308"]),
    (f"{NUM}/numerical-stability/scripts/matrix_condition.py", ["--matrix", "."]),
    (f"{NUM}/linear-solvers/scripts/sparsity_stats.py", ["--matrix", "."]),
    (f"{NUM}/mesh-generation/scripts/mesh_quality.py", ["--dx", "1e12", "--dy", "1e-320"]),
    (f"{NUM}/convergence-study/scripts/richardson_extrapolation.py", ["--spacings", "2,1", "--values", "1,2", "--order", "1e308"]),
    (f"{NUM}/differentiation-schemes/scripts/truncation_error.py", ["--dx", "1e308", "--accuracy", "4"]),
    (f"{NUM}/numerical-integration/scripts/splitting_error_estimator.py", ["--dt", "1e308", "--commutator-norm", "1"]),
    (f"{NUM}/time-stepping/scripts/output_schedule.py", ["--t-start", "0", "--t-end", "1e308", "--interval", "1e-320"]),
    (f"{OPT}/surrogate_builder.py", ["--x", "1,2,3", "--y", "1e308,-1e308,1e308"]),
    (f"{PERF}/timing_analyzer.py", ["--log", "."]),
    (f"{VALID}/preflight_checker.py", ["--config", "."]),
    (f"{ORCH}/sweep_generator.py", ["--base-config", ".", "--params", "a:0:1:2", "--output-dir", "never-created"]),
    (f"{POST}/derived_quantities.py", ["--input", "missing.json", "--quantity", "mass", "--field", "phi"]),
    (f"{POST}/profile_extractor.py", ["--input", "missing.json", "--field", "phi", "--axis", "x"]),
    (f"{POST}/statistical_analyzer.py", ["--input", "missing.json", "--field", "phi"]),
    (f"{POST}/time_series_analyzer.py", ["--input", "missing.json", "--quantity", "e"]),
    (f"{POST}/field_extractor.py", ["--input", "missing.json", "--field", "phi"]),
    (f"{POST}/report_generator.py", ["--input", "missing-dir"]),
    (f"{POST}/comparison_tool.py", ["--simulation", "missing.json", "--reference", "missing.json"]),
    (f"{ONTO}/ontology-mapper/scripts/concept_mapper.py", ["--ontology", "cmso", "--term", " "]),
])
def test_bad_input_exits_2_without_traceback(tmp_path, path, args):
    code, _, stderr = cli(path, *args, "--json", cwd=tmp_path)
    assert code == 2, stderr


# --------------------------------------------------------- parameter-optimization


def test_quasi_random_points_are_not_on_a_line():
    samples = mod(f"{OPT}/doe_generator").generate_doe(2, 200, "quasi-random", 0)["samples"]
    pts = np.array(samples)
    for p in range(-3, 4):
        for q in range(-3, 4):
            if (p, q) != (0, 0):
                assert len(np.unique(np.round((p * pts[:, 0] + q * pts[:, 1]) % 1.0, 6))) > 100
    # every cell of a coarse grid is visited
    assert len({tuple(c) for c in np.floor(pts * 8).astype(int)}) == 64


def test_surrogate_leave_one_out_matches_explicit_refits():
    build = mod(f"{OPT}/surrogate_builder")
    x = [0.0, 0.9, 2.1, 3.0, 4.2, 5.0]
    y = [math.sin(v) for v in x]
    eps = build._rbf_epsilon(x)
    errors = []
    for i in range(len(x)):
        xt, yt = x[:i] + x[i + 1:], y[:i] + y[i + 1:]
        kernel = np.exp(-(np.subtract.outer(xt, xt) / eps) ** 2)
        weights = np.linalg.solve(kernel, yt)
        errors.append(y[i] - np.exp(-((x[i] - np.array(xt)) / eps) ** 2) @ weights)
    assert build.build_surrogate(x, y, "rbf")["metrics"]["cv_error"] == pytest.approx(np.mean(np.square(errors)))
    errors = [y[i] - np.polyval(np.polyfit(x[:i] + x[i + 1:], y[:i] + y[i + 1:], 2), x[i]) for i in range(len(x))]
    assert build.build_surrogate(x, y, "poly")["metrics"]["cv_error"] == pytest.approx(np.mean(np.square(errors)))


# --------------------------------------------------------- performance-profiling


@pytest.mark.parametrize("name,category", [
    ("Newton iteration", "solver"), ("MPI communication", "general"), ("Diffusion equation", "general"),
    ("I/O", "io"), ("io", "io"), ("file_io", "io"), ("MPIIO", "io"), ("Write output", "io"), ("Checkpoint IO", "io"),
])
def test_phase_names_containing_io_letters(name, category):
    assert mod(f"{PERF}/bottleneck_detector")._classify_phase(name) == category


@pytest.mark.parametrize("line,seconds", [
    ("Time for solve: 1.5e-3", 1.5e-3), ("[solve]: 2.0E+01 s", 20.0), ("solve took 250 ms", 0.25),
    ("Phase: solve, Time: 2.5s", 2.5), ("Phase: solve, Time: 3 min", 180.0), ("Time for solve: 12", 12.0),
])
def test_timing_numbers_and_units(tmp_path, line, seconds):
    log = tmp_path / "run.log"
    log.write_text(line + "\n", encoding="utf-8")
    assert mod(f"{PERF}/timing_analyzer").parse_timing_log(str(log)) == [("solve", pytest.approx(seconds))]


# --------------------------------------------------------------- post-processing


def test_comparison_rejects_an_unknown_field(tmp_path):
    a = dump(tmp_path / "a.json", {"y": [1, 2, 3], "phi": [9, 9, 9]})
    code, _, stderr = cli(f"{POST}/comparison_tool.py", "-s", a, "-r", a, "-f", "typo", "--json")
    assert code == 2 and "typo" in stderr and "phi" in stderr


def test_comparison_reads_the_nested_layout(tmp_path):
    a = dump(tmp_path / "a.json", {"fields": {"phi": {"values": [[1, 2], [3, 4]]}}})
    b = dump(tmp_path / "b.json", {"fields": {"phi": {"values": [[1, 2], [3, 6]]}}})
    code, out, _ = cli(f"{POST}/comparison_tool.py", "-s", a, "-r", b, "-f", "phi", "-m", "mae", "--json")
    assert code == 0 and out["metrics"]["mae"]["value"] == 0.5


def test_comparison_sorts_reference_and_does_not_extrapolate(tmp_path):
    a = dump(tmp_path / "a.json", {"x": [0, 1, 2, 3], "y": [0, 1, 2, 3]})
    b = dump(tmp_path / "b.json", {"x": [2, 1, 0], "y": [2, 1, 0]})
    code, out, _ = cli(f"{POST}/comparison_tool.py", "-s", a, "-r", b, "-m", "mae", "--interpolate", "--json")
    assert code == 0
    assert out["metrics"]["mae"]["value"] == 0.0
    assert out["simulation_points"] == 3 and "outside" in out["warnings"][0]


def test_comparison_does_not_claim_interpolation_without_coordinates(tmp_path):
    a = dump(tmp_path / "a.json", {"x": [0, 1], "y": [0, 1]})
    b = dump(tmp_path / "b.json", {"y": [0, 1]})
    code, out, _ = cli(f"{POST}/comparison_tool.py", "-s", a, "-r", b, "--interpolate", "--json")
    assert code == 0 and out["interpolated"] is False and out["warnings"]


def test_truncated_comparison_is_visible_in_json(tmp_path):
    a = dump(tmp_path / "a.json", {"y": [1, 2, 3]})
    b = dump(tmp_path / "b.json", {"y": [1, 2]})
    code, out, _ = cli(f"{POST}/comparison_tool.py", "-s", a, "-r", b, "--json")
    assert code == 0 and "Length mismatch" in out["warnings"][0]


@pytest.mark.parametrize("values,count", [([0, 0.5, 1], 1), ([0, 0.5, 0.5, 1], 1), ([0, 0.5, 0], 0), ([0, 1, 0], 2), ([0.5, 1], 0)])
def test_interfaces_exactly_on_the_threshold(values, count):
    derived = mod(f"{POST}/derived_quantities")
    assert derived.compute_interface_area(values, 0.5, {"dx": 1.0})["crossings"] == count
    found = mod(f"{POST}/profile_extractor").detect_interface(values, list(range(len(values))), 0.5)
    assert found["count"] == count


def test_interface_position_on_a_sample():
    found = mod(f"{POST}/profile_extractor").detect_interface([0, 0.5, 1], [0.0, 2.0, 4.0], 0.5)
    assert found["crossings"][0]["position"] == 2.0


def test_line_profile_uses_physical_distance(tmp_path):
    f = dump(tmp_path / "f.json", {"phi": [[0, 1], [2, 3]], "Lx": 3, "Ly": 4})
    script = f"{POST}/profile_extractor.py"
    code, out, _ = cli(script, "-i", f, "-f", "phi", "--start", "0,0", "--end", "1,1", "-n", "3", "--json")
    assert code == 0
    assert out["line_length"] == 5.0 and out["coordinates"] == [0.0, 2.5, 5.0]
    code, _, stderr = cli(script, "-i", f, "-f", "phi", "--start", "0,0", "--end", "5,0", "--json")
    assert code == 2 and "outside" in stderr


def test_axis_profile_uses_dx_and_the_nearest_row(tmp_path):
    field = [[row * 10 + col for col in range(3)] for row in range(101)]
    f = dump(tmp_path / "f.json", {"phi": field, "dx": 0.5})
    code, out, _ = cli(f"{POST}/profile_extractor.py", "-i", f, "-f", "phi", "--axis", "x", "--slice-position", "0.29", "--json")
    assert code == 0
    assert out["coordinates"] == [0.0, 0.5, 1.0]
    assert out["slice_index"] == 29  # 0.29 * 100 is 28.999999999999996


def test_missing_samples_are_not_dropped(tmp_path):
    f = dump(tmp_path / "f.json", {"phi": [1, None, 0, 1]})
    assert cli(f"{POST}/derived_quantities.py", "-i", f, "-f", "phi", "-q", "volume_fraction", "--json")[0] == 2
    assert cli(f"{POST}/statistical_analyzer.py", "-i", f, "-f", "phi", "--region", "x>1", "--json")[0] == 2


def test_total_variation_converges_under_refinement():
    tv = mod(f"{POST}/derived_quantities").compute_total_variation
    values = []
    for n in (10, 20, 40):
        d = 1.0 / n
        step = [[1.0 if i >= n // 2 else 0.0 for i in range(n)] for _ in range(n)]
        values.append(tv(step, {"dx": d, "dy": d})["total_variation"])
    assert values == pytest.approx([1.0, 1.0, 1.0])  # jump of 1 along an edge of length 1


def test_region_and_binds_tighter_than_or():
    pred = mod(f"{POST}/statistical_analyzer").parse_region_condition("x<1 or x>2 and y>0")
    assert pred({"x": 0.0, "y": 0.0}) is True
    assert pred({"x": 3.0, "y": 0.0}) is False
    assert pred({"x": 3.0, "y": 1.0}) is True


def test_region_on_a_missing_axis_is_an_error(tmp_path):
    f = dump(tmp_path / "f.json", {"phi": [[0, 1], [2, 3]]})
    code, _, stderr = cli(f"{POST}/statistical_analyzer.py", "-i", f, "-f", "phi", "--region", "z<1 or x>=0", "--json")
    assert code == 2 and "z" in stderr


def test_one_outlier_is_not_a_second_mode():
    stats = mod(f"{POST}/statistical_analyzer")
    values = [i / 1000 for i in range(1000)] + [50.0]
    assert stats.detect_distribution_type(values, stats.compute_histogram(values, 50))["type"] != "bimodal"
    two_phase = [0.0] * 500 + [1.0] * 500 + [0.5] * 5
    assert stats.detect_distribution_type(two_phase, stats.compute_histogram(two_phase, 50))["type"] == "bimodal"


def test_fractional_percentiles_keep_their_name():
    result = mod(f"{POST}/statistical_analyzer").compute_percentiles([0.0, 100.0], [2.5, 2.9, 50])
    assert result == pytest.approx({"p2.5": 2.5, "p2.9": 2.9, "p50": 50.0})


def test_constant_and_growing_series():
    series = mod(f"{POST}/time_series_analyzer")
    assert series.detect_monotonicity([5, 5, 5])["direction"] == "constant"
    assert series.compute_convergence_rate([1.0, 10.0, 100.0])["type"] == "diverging"
    assert series.compute_convergence_rate([1.0, 1.0, 1.0])["type"] == "stalled"
    assert series.compute_rate_of_change([1, 2, 3], [0, 0, 1]) == [None, 1.0]


def test_report_uses_the_numerically_last_file(tmp_path):
    dump(tmp_path / "field_9.json", {"phi": [9, 9]})
    dump(tmp_path / "field_10.json", {"phi": [10, 10]})
    report = mod(f"{POST}/report_generator").generate_report(str(tmp_path), ["all"])
    assert report["statistics"]["final_state_statistics"]["phi"]["max"] == 10


def test_report_flags_nan_fields(tmp_path):
    (tmp_path / "field_1.json").write_text('{"phi": [[1, NaN], [0, null]]}', encoding="utf-8")
    report = mod(f"{POST}/report_generator").generate_report(str(tmp_path), ["all"])
    assert report["validation"]["passed"] is False
    assert report["statistics"]["final_state_statistics"]["phi"]["invalid_samples"] == 2


def test_report_separates_stalled_from_converged(tmp_path):
    report = mod(f"{POST}/report_generator")

    def residual(history):
        dump(tmp_path / "history.json", {"residual": history})
        return report.analyze_history_files(str(tmp_path), ["history.json"])["convergence"]["residual"]

    stalled = residual([1.0] + [0.1] * 12)
    assert stalled["converged"] is False and stalled["stalled"] is True
    falling = residual([10.0 ** -k for k in range(12)])
    assert falling["converged"] is True and falling["stalled"] is False


# ------------------------------------------------------ simulation-orchestrator


def _campaign(tmp_path, configs, **job):
    for name in configs:
        dump(tmp_path / name, {"dt": 1})
    dump(tmp_path / "manifest.json", {"configs": configs})
    return mod(f"{ORCH}/campaign_manager").init_campaign(str(tmp_path), "run {config}", **job)


def test_config_file_is_not_taken_as_its_own_result(tmp_path):
    _campaign(tmp_path, ["run_a.json"])
    assert mod(f"{ORCH}/job_tracker").update_all_jobs(str(tmp_path))["status_counts"]["pending"] == 1
    assert mod(f"{ORCH}/result_aggregator").aggregate_results(str(tmp_path), "dt")["summary"]["completed"] == 0


def test_tracker_uses_the_campaign_output_pattern(tmp_path):
    _campaign(tmp_path, ["config_0000.json"], output_pattern="final_{job_id}.json")
    dump(tmp_path / "final_job_0000.json", {"m": 1})
    assert mod(f"{ORCH}/job_tracker").update_all_jobs(str(tmp_path))["status_counts"]["completed"] == 1
    assert mod(f"{ORCH}/result_aggregator").aggregate_results(str(tmp_path), "m")["summary"]["completed"] == 1


def test_requeued_job_does_not_fall_back_to_failed(tmp_path):
    _campaign(tmp_path, ["config_0000.json"])
    tracker = mod(f"{ORCH}/job_tracker")
    tracker.mark_job_status(str(tmp_path), "job_0000", "failed", exit_code=1)
    tracker.mark_job_status(str(tmp_path), "job_0000", "pending")
    assert tracker.update_all_jobs(str(tmp_path))["status_counts"]["pending"] == 1


def test_init_does_not_erase_recorded_progress(tmp_path):
    _campaign(tmp_path, ["config_0000.json"])
    _campaign(tmp_path, ["config_0000.json"])  # nothing recorded yet: allowed
    mod(f"{ORCH}/job_tracker").mark_job_status(str(tmp_path), "job_0000", "completed")
    with pytest.raises(ValueError, match="--force"):
        _campaign(tmp_path, ["config_0000.json"])
    _campaign(tmp_path, ["config_0000.json"], force=True)


def test_aggregator_reports_unusable_results(tmp_path):
    _campaign(tmp_path, [f"config_000{i}.json" for i in range(4)])
    dump(tmp_path / "result_0000.json", {"m": 1})
    dump(tmp_path / "result_0001.json", [1, 2])
    (tmp_path / "result_0002.json").write_text('{"m": NaN}', encoding="utf-8")
    result = mod(f"{ORCH}/result_aggregator").aggregate_results(str(tmp_path), "m")
    assert result["failed_runs"] == ["job_0001"]
    assert result["missing_metric_runs"] == ["job_0002"]


def test_csv_export_quotes_and_flattens(tmp_path):
    out = tmp_path / "t.csv"
    mod(f"{ORCH}/result_aggregator").export_table(
        {"all_results": [{"job_id": "job_0000", "value": 1.0, "params": {"note": "a,b", "p": {"dt": 2, "L": [1, 2]}}}]},
        str(out))
    with open(out, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows == [{"job_id": "job_0000", "value": "1.0", "note": "a,b", "p.L": "[1, 2]", "p.dt": "2"}]


def test_sweep_limits_and_duplicates():
    sweep = mod(f"{ORCH}/sweep_generator")
    with pytest.raises(ValueError, match="maximum"):
        sweep.generate_grid(sweep.parse_params("a:0:1:20000,b:0:1:20000"))
    for params in ("a:0:1:2,a:2:3:2", "a:0:1:2,a.b:2:3:2"):
        with pytest.raises(ValueError):
            sweep.parse_params(params)
    assert sweep.linspace(0.1, 0.7, 4)[-1] == 0.7


def test_sweep_warns_about_unknown_parameter_and_keeps_small_values(tmp_path):
    base = dump(tmp_path / "base.json", {"dt": 1})
    script = f"{ORCH}/sweep_generator.py"
    code, out, _ = cli(script, "--base-config", base, "--params", "dtt:1e-10:5e-10:2", "--method", "grid", "--output-dir", tmp_path / "s", "--json")
    assert code == 0
    assert out["parameter_space"]["dtt"] == [1e-10, 5e-10]
    assert "dtt" in out["warnings"][0]


# --------------------------------------------------------- simulation-validator


def test_preflight_blocks_nan_and_null():
    check = mod(f"{VALID}/preflight_checker").preflight_check
    report = check({"dt": float("nan"), "dx": None}, ["dt", "dx"], {"dt": (0.0, 1.0)}, None, 1e-9)
    assert report["status"] == "BLOCK" and len(report["blockers"]) == 2


def test_preflight_reads_yaml_comments_and_quotes(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text("dt: 0.01  # seconds\nname: 'run #1'\n", encoding="utf-8")
    assert mod(f"{VALID}/preflight_checker").load_config(str(path))["dt"] == 0.01


@pytest.mark.parametrize("text", [
    "max_iter = 100", "max iterations: 500", "divergence-free velocity field", "max divergence: 1e-12",
    "exploring parameter space", "L_inf = 1e-5", "inf-norm of residual 1e-9",
])
def test_healthy_log_lines_are_not_failures(text):
    assert mod(f"{VALID}/failure_diagnoser").diagnose(text)["probable_causes"] == ["Unknown"]


@pytest.mark.parametrize("text", [
    "KSP_DIVERGED_ITS", "divergence detected", "Residual exploding: 1e+38", "reached max_iter", "maximum number of iterations exceeded: max iterations hit",
])
def test_real_failures_are_still_found(text):
    assert "Convergence failure" in mod(f"{VALID}/failure_diagnoser").diagnose(text)["probable_causes"]


def test_logs_in_other_encodings_are_readable(tmp_path):
    log = tmp_path / "run.log"
    log.write_bytes("température: NaN\n".encode("latin-1"))
    code, out, _ = cli(f"{VALID}/failure_diagnoser.py", "--log", log, "--json")
    assert code == 0 and "Numerical blow-up" in out["results"]["probable_causes"]
    assert cli(f"{VALID}/runtime_monitor.py", "--log", log, "--json")[0] == 0


def test_monitor_finds_gradual_growth_and_reads_fortran_numbers(tmp_path):
    log = tmp_path / "run.log"
    log.write_text("\n".join(f"residual = {1e-6 * 5 ** i:.3e}" for i in range(10)) + "\ndt = 0.1000D-02\n", encoding="utf-8")
    code, out, _ = cli(f"{VALID}/runtime_monitor.py", "--log", log, "--json")
    assert code == 0
    assert any("gradually" in a for a in out["results"]["alerts"])
    assert out["results"]["dt_stats"]["last"] == pytest.approx(1e-3)


def test_mass_check_has_no_hidden_unit_scale():
    validate = mod(f"{VALID}/result_validator").validate_metrics
    lost_half = validate({"mass_initial": 1e-18, "mass_final": 5e-19}, None, None, 1e-3)
    assert lost_half["checks"]["mass_conserved"] is False
    symmetric = validate({"mass_initial": 0.0, "mass_final": 1e-10}, None, None, 1e-3)
    assert symmetric["checks"]["mass_conserved"] is True


# -------------------------------------------------- hpc, robustness, data, V&V


def _slurm(*args):
    return cli(SLURM, "--job-name", "a", *args, "--json", "--", "./sim")


@pytest.mark.parametrize("flag", ["--output", "--error", "--mail-user", "--mail-type"])
def test_slurm_directives_cannot_inject_commands(flag):
    assert _slurm("--time", "01:00:00", flag, "x\ntouch /tmp/pwned")[0] == 2


def test_slurm_accepts_normal_paths_and_mail():
    code, out, _ = _slurm("--time", "01:00:00", "--output", "logs/%x-%j.out", "--error", "my logs/e.txt",
                          "--mail-user", "a.b+c@uni-x.de", "--mail-type", "END,FAIL")
    assert code == 0
    directives = out["results"]["directives"]
    assert "#SBATCH --output=logs/%x-%j.out" in directives
    assert '#SBATCH --error="my logs/e.txt"' in directives
    assert "#SBATCH --mail-user=a.b+c@uni-x.de" in directives


@pytest.mark.parametrize("args", [
    ("--time", "00:00:00"), ("--time", "01:00:00", "--gpu-type", "a100"), ("--time", "01:00:00", "--ntasks", "0"),
])
def test_slurm_rejects_misleading_requests(args):
    assert _slurm(*args)[0] == 2


def test_slurm_oversubscription_with_total_tasks():
    code, out, _ = _slurm("--time", "01:00:00", "--ntasks", "64", "--cpus-per-task", "8", "--cores-per-node", "64")
    assert code == 0 and "Oversubscription" in out["results"]["warnings"][0]


def test_slurm_keeps_a_double_dash_of_the_user_command():
    code, out, _ = cli(SLURM, "--job-name", "a", "--time", "01:00:00", "--json", "--", "./run", "--", "--flag")
    assert code == 0 and out["results"]["run_line"].endswith("./run -- --flag")


def _symptoms(text):
    triage = mod("skills/robustness/simulation-failure-triage/scripts/failure_triage")
    return triage.triage_failure("VASP", "runtime", [], text, None)["evidence"]["symptoms"]


def test_triage_matches_words_not_letters():
    assert _symptoms("nanoindentation run, dominant slip, skilled user\nPOTCAR: PAW_PBE Fe 06Sep2000") == []
    assert _symptoms("Energy = NaN at step 5") == ["nan"]
    assert _symptoms("WARNING: type information on POSCAR and POTCAR are incompatible") == ["bad-pseudopotential"]
    assert _symptoms("All pair coeffs are not set") == ["missing-potential"]


def test_packager_accepts_compound_units():
    packager = next((ROOT / "skills/data-management/fair-simulation-packager/scripts").glob("*.py"))
    parse = mod(packager.relative_to(ROOT).as_posix()).parse_units
    units = {"D": "m^2/s", "k": "W/(m*K)", "T": "°C", "s": "J m^-3"}
    assert parse(",".join(f"{k}={v}" for k, v in units.items())) == units
    with pytest.raises(ValueError):
        parse("D=m;rm")


def test_sub_first_order_methods_can_pass_verification():
    plan = mod("skills/verification-validation/benchmark-and-mms-planner/scripts/benchmark_mms_planner").plan_vv
    protocol = plan("advection", "u", 1, 0.5, "analytic", "medium")["refinement_protocol"]
    assert protocol["accept_observed_order_min"] == pytest.approx(0.4)


def test_workflow_mapper_matches_words():
    recommend = mod(f"{FLOW}/workflow-engine-mapper/scripts/workflow_engine_mapper").recommend_engine

    def dag(task):
        return recommend(task, "general", 1, False, False, False, "auto")["dag_pattern"]

    assert dag("electrostatic potential of one molecule in Germany") == "linear"
    assert dag("band structure and DOS") == "relax -> static -> property branches"
    assert dag("parameter sweep") == "map over structures/parameters -> collect -> rank"


# -------------------------------------------------------------------- ontology

OWL = """<?xml version="1.0"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:owl="http://www.w3.org/2002/07/owl#"
 xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#" xmlns:obo="http://purl.obolibrary.org/obo/">
<owl:Class rdf:about="http://x/CrystalStructure"><rdfs:label>Crystal Structure</rdfs:label></owl:Class>
<owl:Class rdf:about="http://x/UnitCell"><rdfs:label>Unit Cell</rdfs:label>
 <rdfs:subClassOf><owl:Restriction/></rdfs:subClassOf><rdfs:subClassOf rdf:resource="http://x/CrystalStructure"/>
 <obo:IAO_0000115>Smallest repeating unit</obo:IAO_0000115></owl:Class>
<owl:Class rdf:about="http://x/Sample"><rdfs:subClassOf rdf:resource="http://other/Entity"/></owl:Class>
<owl:ObjectProperty rdf:about="http://x/has"><rdfs:domain><owl:Class><owl:unionOf rdf:parseType="Collection">
 <rdf:Description rdf:about="http://x/Sample"/><rdf:Description rdf:about="http://x/UnitCell"/></owl:unionOf>
 </owl:Class></rdfs:domain></owl:ObjectProperty></rdf:RDF>"""


def test_owl_parser_reads_restrictions_definitions_unions_and_labels(tmp_path):
    path = tmp_path / "o.owl"
    path.write_text(OWL, encoding="utf-8")
    parsed = mod(f"{ONTO}/ontology-explorer/scripts/owl_parser").parse_owl(str(path))
    cell = next(c for c in parsed["classes"] if c["label"] == "Unit Cell")
    assert cell["parent"] == "CrystalStructure"
    assert cell["description"] == "Smallest repeating unit"
    assert parsed["object_properties"][0]["domain"] == "Sample | UnitCell"
    assert parsed["class_hierarchy"] == {"Crystal Structure": {"Unit Cell": {}}, "Sample": {}}


def test_class_browser_survives_a_cyclic_hierarchy():
    classes = {"A": {"parent": "B", "children": ["B"]}, "B": {"parent": "A", "children": ["A"]}}
    result = mod(f"{ONTO}/ontology-explorer/scripts/class_browser").browse_class({"classes": classes}, class_name="A")
    assert result["subtree"] == {"B": {}}


def _annotate(sample):
    return cli(f"{ONTO}/ontology-mapper/scripts/sample_annotator.py", "--ontology", "cmso", "--sample", json.dumps(sample), "--json")


def test_annotator_normalizes_common_input_and_rejects_the_rest():
    code, out, _ = _annotate({"material": "hafnium", "system": "Cubic", "structure": "FCC", "lattice_a": "3.6", "space_group": "225"})
    assert code == 0
    values = [a.get("value") for a in out["results"]["annotations"]]
    assert "Hf" in values and 3.6 in values and 225 in values
    assert _annotate({"material": "copper", "system": "round"})[0] == 2
    assert _annotate({"material": "copper", "lattice_a": "big"})[0] == 2


def test_polymer_is_not_a_polycrystal():
    assert _annotate({"material": "polymer"})[1]["results"]["material_type"] != "Polycrystal"
    assert _annotate({"material": "polycrystalline steel"})[1]["results"]["material_type"] == "Polycrystal"


def test_unknown_elements_are_reported():
    annotations = _annotate({"elements": ["Fe", "Xx"]})[1]["results"]["annotations"]
    assert any("Xx" in a.get("message", "") for a in annotations)


def test_relationships_need_known_classes():
    check = mod(f"{ONTO}/ontology-validator/scripts/relationship_checker").check_relationships
    summary = {
        "classes": {"Sample": {"parent": None}, "Atomic Sample": {"parent": "Sample"}, "Cell": {"parent": None}},
        "object_properties": {"free": {}, "has": {"domain": "Sample", "range": "Cell | Sample"}},
    }

    def valid(subject, prop, obj):
        return check(summary, [{"subject_class": subject, "property": prop, "object_class": obj}])["valid"]

    assert valid("atomic sample", "has", "cell") and valid("Sample", "free", "Cell")
    assert not valid("Nope", "free", "Cell") and not valid("", "has", "Cell")
    with pytest.raises(ValueError):
        check(summary, ["not an object"])


def test_annotation_without_class_is_not_valid():
    check = mod(f"{ONTO}/ontology-validator/scripts/schema_checker").check_schema
    assert check({"classes": {"Sample": {}}}, {}, {"clas": "Sample"})["valid"] is False
