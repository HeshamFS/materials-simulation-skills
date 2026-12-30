#!/usr/bin/env python3
"""Exact moments and Sobol indices for a two-input bilinear benchmark."""

import argparse
import json
import math
import sys
from fractions import Fraction


def compute(a: float, b: float, c: float = 0.0, d: float = 0.0) -> dict:
    """Propagate independent uniform X, Y on [-1, 1] through c + aX + bY + dXY."""
    if not all(math.isfinite(value) for value in (a, b, c, d)):
        raise ValueError("All coefficients must be finite.")

    # The three centered terms are orthogonal. Keep their variances exact
    # until normalization so squaring a large coefficient cannot overflow.
    vx = Fraction(a) ** 2 / 3
    vy = Fraction(b) ** 2 / 3
    vxy = Fraction(d) ** 2 / 9
    total = vx + vy + vxy
    if not total:
        return {"mean": c, "variance": 0.0, "sobol": None}

    try:
        variance = float(total)
    except OverflowError as exc:
        raise ValueError("Variance is too large. Rescale the response.") from exc
    if variance == 0:
        raise ValueError("Variance is too small. Rescale the response.")

    return {
        "mean": c,
        "variance": variance,
        "sobol": {
            "first_x": float(vx / total),
            "first_y": float(vy / total),
            "interaction_xy": float(vxy / total),
            "total_x": float((vx + vxy) / total),
            "total_y": float((vy + vxy) / total),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compute moments and Sobol indices of c + aX + bY + dXY "
        "for independent X, Y uniform on [-1, 1]."
    )
    parser.add_argument("--a", type=float, required=True, help="Coefficient of X")
    parser.add_argument("--b", type=float, required=True, help="Coefficient of Y")
    parser.add_argument("--c", type=float, default=0.0, help="Constant offset (default 0)")
    parser.add_argument("--d", type=float, default=0.0, help="Coefficient of XY (default 0)")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON")
    args = parser.parse_args()
    inputs = {"a": args.a, "b": args.b, "c": args.c, "d": args.d}
    try:
        results = compute(**inputs)
    except ValueError as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}))
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    notes = [
        "X and Y are independent and uniform on [-1, 1].",
        "Mean uses response units, variance uses squared response units, and indices are dimensionless.",
    ]
    if results["sobol"] is None:
        notes.append("Sobol indices are undefined for a constant response.")
    if args.json:
        print(json.dumps({"inputs": inputs, "results": results, "notes": notes}, allow_nan=False))
    else:
        print(f"Mean: {results['mean']}\nVariance: {results['variance']}")
        if results["sobol"] is not None:
            for name, value in results["sobol"].items():
                print(f"{name}: {value}")
        print(*notes, sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
