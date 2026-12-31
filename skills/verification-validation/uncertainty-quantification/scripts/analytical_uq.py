#!/usr/bin/env python3
"""Analytical uncertainty propagation and Sobol sensitivity benchmarks."""

import argparse
import json
import math
import sys
from collections.abc import Sequence
from decimal import Decimal, localcontext
from fractions import Fraction
from numbers import Real


def _finite(value, name):
    try:
        if isinstance(value, (Real, Decimal)) and not isinstance(value, bool) and math.isfinite(value):
            # Preserve exact coefficients through centering, including cancellation
            # between a large integer coefficient and a nonzero input mean.
            return value if isinstance(value, (int, Fraction, Decimal)) else float(value)
    except OverflowError:
        pass
    raise ValueError(f"{name} must be a finite real number.")


def _output(value, name):
    """Distinguish a true zero from a positive variance rounded down to zero."""
    try:
        result = float(value)
    except OverflowError:
        result = math.inf
    if not math.isfinite(result):
        raise ValueError(f"{name} is too large. Rescale the response.")
    if value and not result:
        raise ValueError(f"{name} is too small. Rescale the response.")
    return result


def _moments(name, uniform, normal):
    if uniform is not None and normal is not None:
        raise ValueError(f"Choose one distribution for {name}.")
    if uniform is None and normal is None:
        return Fraction(0), Fraction(1, 3)
    pair = normal if normal is not None else uniform
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        raise ValueError(f"{name} requires two distribution parameters.")
    p, q = (Fraction(_finite(v, name)) for v in pair)
    if normal is not None:
        if q <= 0:
            raise ValueError(f"{name} standard deviation must be positive.")
        return p, q**2
    if p >= q:
        raise ValueError(f"{name} uniform bounds require low < high.")
    return (p + q) / 2, (q - p)**2 / 12


def compute(a: float, b: float, c: float = 0.0, d: float = 0.0, *,
            x_uniform=None, y_uniform=None, x_normal=None, y_normal=None) -> dict:
    """Propagate independent X, Y through c + aX + bY + dXY. Default to U[-1, 1]."""
    a, b, c, d = (Fraction(_finite(v, k)) for k, v in zip("abcd", (a, b, c, d)))
    mx, var_x = _moments("X", x_uniform, x_normal)
    my, var_y = _moments("Y", y_uniform, y_normal)

    # Center both inputs before the ANOVA decomposition. Nonzero means move
    # part of the product into each main effect. Normalize before rounding.
    mean = _output(c + a * mx + b * my + d * mx * my, "Mean")
    vx = (a + d * my)**2 * var_x
    vy = (b + d * mx)**2 * var_y
    vxy = d**2 * var_x * var_y
    total = vx + vy + vxy
    if not total:
        return {"mean": mean, "variance": 0.0, "sobol": None}
    return {
        "mean": mean,
        "variance": _output(total, "Variance"),
        "sobol": {
            "first_x": float(vx / total),
            "first_y": float(vy / total),
            "interaction_xy": float(vxy / total),
            "total_x": float((vx + vxy) / total),
            "total_y": float((vy + vxy) / total),
        },
    }


def compute_ishigami(a: float = 7.0, b: float = 0.1) -> dict:
    """sin(X1) + a sin^2(X2) + b X3^4 sin(X1), independent Xi uniform on [-pi, pi]."""
    a = Fraction(_finite(a, "a"))
    b = Fraction(_finite(b, "b"))
    t = b * Fraction(math.pi)**4
    v1 = (1 + t / 5)**2 / 2
    v2 = a**2 / 8
    v13 = 8 * t**2 / 225
    total = v1 + v2 + v13
    return {
        "mean": _output(a / 2, "Mean"),
        "variance": _output(total, "Variance"),
        "sobol": {
            "first_1": float(v1 / total),
            "first_2": float(v2 / total),
            "first_3": 0.0,
            "interaction_1_3": float(v13 / total),
            "total_1": float((v1 + v13) / total),
            "total_2": float(v2 / total),
            "total_3": float(v13 / total),
        },
    }


def compute_sobol_g(parameters: Sequence[float]) -> dict:
    """Sobol G-function on the independent unit hypercube, one parameter per input."""
    if not isinstance(parameters, Sequence) or isinstance(parameters, (str, bytes)) or not parameters:
        raise ValueError("Supply at least one G-function parameter.")
    # V_new = (1 + V_old)(1 + v_i) - 1. Accumulate without subtracting
    # nearly equal numbers. Bounded precision avoids growing rational products.
    with localcontext() as ctx:
        ctx.prec = 40
        parts = []
        total = Decimal(0)
        for i, value in enumerate(parameters, 1):
            a = Decimal.from_float(float(_finite(value, f"Parameter {i}")))
            if a < 0:
                raise ValueError("G-function parameters must be nonnegative.")
            v = 1 / (3 * (1 + a)**2)
            parts.append(v)
            total += (1 + total) * v
            if total.adjusted() > sys.float_info.max_10_exp:
                raise ValueError("Variance is too large. Reduce the dimension or increase parameters.")

        variance = _output(total, "Variance")
        indices = {}
        for i, v in enumerate(parts, 1):
            indices[f"first_{i}"] = float(v / total)
            indices[f"total_{i}"] = float(v * (1 + total) / ((1 + v) * total))
    return {"mean": 1.0, "variance": variance, "sobol": indices}


def compare_sobol(exact: dict | None, estimates: dict, atol: float | None = None) -> dict:
    """Compare any subset of the named indices without clipping noisy estimates."""
    if exact is None:
        raise ValueError("Sobol indices are undefined for a constant response.")
    if not isinstance(estimates, dict) or not estimates:
        raise ValueError("Supply at least one Sobol estimate.")
    if atol is not None:
        atol = float(_finite(atol, "Absolute tolerance"))
        if atol < 0:
            raise ValueError("Absolute tolerance must be nonnegative.")
    comparison = {}
    for key, value in estimates.items():
        if key not in exact:
            raise ValueError(f"Unknown Sobol index: {key}")
        estimate = float(_finite(value, key))
        reference = float(_finite(exact[key], key))
        error = abs(estimate - reference)
        row = {"estimate": estimate, "exact": reference, "absolute_error": error}
        if atol is not None:
            row["within_tolerance"] = error <= atol
        comparison[key] = row
    return comparison


def _evaluate(args):
    coeffs = {k: getattr(args, k) for k in "abcd" if getattr(args, k) is not None}
    laws = {k: getattr(args, k) for k in ("x_uniform", "x_normal", "y_uniform", "y_normal")
            if getattr(args, k) is not None}
    if args.model == "bilinear":
        if args.g_params is not None or not {"a", "b"} <= coeffs.keys():
            raise ValueError("Bilinear requires --a and --b and does not accept --g-params.")
        inputs = {"c": 0.0, "d": 0.0, **coeffs, **laws}
        results = compute(**inputs)
        notes = ["X and Y are independent. Unspecified inputs are uniform on [-1, 1]."]
    elif args.model == "ishigami":
        if laws or args.g_params is not None or coeffs.keys() - {"a", "b"}:
            raise ValueError("Ishigami accepts only --a and --b as model parameters.")
        params = {"a": 7.0, "b": 0.1, **coeffs}
        results = compute_ishigami(**params)
        inputs = {"model": args.model, **params}
        notes = ["X1, X2 and X3 are independent and uniform on [-pi, pi] in radians."]
    else:
        if laws or coeffs or args.g_params is None:
            raise ValueError("Sobol G requires --g-params and accepts no other model parameters.")
        results = compute_sobol_g(args.g_params)
        inputs = {"model": args.model, "g_params": args.g_params}
        notes = ["Inputs are independent and uniform on [0, 1], numbered from 1 in parameter order."]

    if args.estimate:
        estimates = {}
        for pair in args.estimate:
            key, sep, value = pair.partition("=")
            if not key or not sep or not value or key in estimates:
                raise ValueError("Supply each --estimate as a unique NAME=VALUE.")
            estimates[key] = float(value)
        results["comparison"] = compare_sobol(results["sobol"], estimates, args.atol)
        inputs["estimates"] = estimates
        if args.atol is not None:
            inputs["atol"] = args.atol
        notes.append("Absolute errors use the supplied estimates. Allow for Monte Carlo sampling uncertainty.")
    elif args.atol is not None:
        raise ValueError("--atol requires at least one --estimate.")

    notes.append("Mean uses response units, variance uses squared response units, and indices are dimensionless.")
    if results["sobol"] is None:
        notes.append("Sobol indices are undefined for a constant response.")
    return {"inputs": inputs, "results": results, "notes": notes}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--model", default="bilinear", choices=("bilinear", "ishigami", "sobol-g"),
                        help="Default: bilinear c + aX + bY + dXY")
    parser.add_argument("--a", type=float, help="X coefficient or Ishigami a (default 7)")
    parser.add_argument("--b", type=float, help="Y coefficient or Ishigami b (default 0.1)")
    parser.add_argument("--c", type=float, help="Bilinear offset (default 0)")
    parser.add_argument("--d", type=float, help="Bilinear XY coefficient (default 0)")
    for name in ("x", "y"):
        group = parser.add_mutually_exclusive_group()
        group.add_argument(f"--{name}-uniform", type=float, nargs=2, metavar=("LOW", "HIGH"),
                           help=f"Bilinear {name.upper()} bounds (default -1 1)")
        group.add_argument(f"--{name}-normal", type=float, nargs=2, metavar=("MEAN", "STD"),
                           help=f"Bilinear {name.upper()} Gaussian mean and standard deviation")
    parser.add_argument("--g-params", type=float, nargs="+", help="Sobol G nonnegative parameters in input order")
    parser.add_argument("--estimate", action="append", metavar="NAME=VALUE",
                        help="Compare a Sobol estimate, e.g. first_1=0.31 (repeatable)")
    parser.add_argument("--atol", type=float, help="Optional absolute tolerance for each estimate")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON")
    args = parser.parse_args()
    try:
        if any(not arg.isprintable() for arg in sys.argv[1:]):
            raise ValueError("Control characters are not allowed.")
        payload = _evaluate(args)
    except ValueError as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}))
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(payload, allow_nan=False))
    else:
        results = payload["results"]
        print(f"Mean: {results['mean']}\nVariance: {results['variance']}")
        for name, value in (results["sobol"] or {}).items():
            print(f"{name}: {value}")
        for name, row in results.get("comparison", {}).items():
            verdict = ""
            if "within_tolerance" in row:
                verdict = " (within tolerance)" if row["within_tolerance"] else " (outside tolerance)"
            print(f"{name} estimate: {row['estimate']}, absolute error: {row['absolute_error']}{verdict}")
        print(*payload["notes"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
