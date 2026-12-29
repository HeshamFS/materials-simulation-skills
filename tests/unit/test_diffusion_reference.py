import json
import math

import pytest

from tests.unit._utils import load_module


reference = load_module(
    "diffusion_reference",
    "skills/verification-validation/benchmark-and-mms-planner/scripts/diffusion_reference.py",
)
compute = reference.compute


def test_half_life_and_outward_flux_on_both_ends():
    alpha = 0.3
    time = math.log(2) / (alpha * math.pi**2)
    middle = compute("decay-1d", 0.5, time=time, alpha0=alpha)
    assert middle["u"] == pytest.approx(0.5)
    assert middle["source"] == 0.0
    assert middle["flux"]["x"] == 0.0
    for x, face in [(0, "x_min"), (1, "x_max")]:
        end = compute("decay-1d", x, time=time, alpha0=alpha)
        assert end["u"] == 0.0
        assert end["outward_flux"] == pytest.approx({face: alpha * math.pi / 2})


def test_variable_coefficient_at_an_asymmetric_point():
    result = compute("variable-2d", 0.5, 0.25, math.log(2), alpha0=0.5)
    assert result["alpha"] == 1.0
    assert result["u"] == pytest.approx(39 / 64)
    assert result["source"] == pytest.approx(-271 / 64)
    assert result["flux"] == pytest.approx({"x": -3 / 8, "y": -7 / 16})
    assert result["outward_flux"] == {}


def test_each_corner_has_two_separate_outward_fluxes():
    assert compute("variable-2d", 0, 1)["outward_flux"] == {"x_min": 3, "y_max": -18}
    assert compute("variable-2d", 1, 0)["outward_flux"] == {"x_max": -8, "y_min": 2}


def test_variable_coefficient_residual_converges_at_second_order():
    # Reconstruct div(alpha grad u) from neighboring values and face averages.
    # No analytic gradients or fluxes from the script enter this stencil.
    x, y, time = 0.375, 0.625, 0.4

    def sample(dx=0, dy=0, dt=0):
        return compute("variable-2d", x + dx, y + dy, time + dt, alpha0=0.7)

    center = sample()
    errors = []
    for h in (1 / 8, 1 / 16, 1 / 32):
        ut = (sample(dt=h)["u"] - sample(dt=-h)["u"]) / (2 * h)
        divergence = 0.0
        for dx, dy in [(h, 0), (-h, 0), (0, h), (0, -h)]:
            neighbor = sample(dx, dy)
            alpha_face = (neighbor["alpha"] + center["alpha"]) / 2
            divergence += alpha_face * (neighbor["u"] - center["u"]) / h**2
        errors.append(abs(ut - divergence - center["source"]))
    for coarse, fine in zip(errors, errors[1:]):
        assert math.log2(coarse / fine) == pytest.approx(2, abs=0.01)


@pytest.mark.parametrize("overrides", [
    {"case": "unknown"}, {"x": -0.01}, {"x": 1.1}, {"x": math.nan},
    {"y": None}, {"y": -1}, {"y": math.inf}, {"time": -1}, {"time": math.nan},
    {"alpha0": 0}, {"alpha0": -1}, {"alpha0": math.inf}, {"alpha0": 1e308},
    {"case": "decay-1d", "y": 0},
])
def test_invalid_inputs_and_nonfinite_results_are_rejected(overrides):
    with pytest.raises(ValueError):
        compute(**({"case": "variable-2d", "x": 0.5, "y": 0.5} | overrides))


def test_numeric_runtime_error_is_distinct_from_invalid_input(monkeypatch, capsys):
    def fail(**kwargs):
        raise ArithmeticError("numeric failure")

    monkeypatch.setattr(reference, "compute", fail)
    assert reference.main(["--case", "decay-1d", "--x", "0", "--json"]) == 1
    assert json.loads(capsys.readouterr().out) == {"error": "numeric failure"}
