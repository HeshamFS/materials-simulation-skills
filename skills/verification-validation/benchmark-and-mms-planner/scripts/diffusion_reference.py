#!/usr/bin/env python3
"""Evaluate exact data for the planner's two transient diffusion checks."""

import argparse
import json
import math
import sys


CASES = ("decay-1d", "variable-2d")


def compute(case, x, y=None, time=0.0, alpha0=1.0):
    """Sample u_t = div(alpha grad u) + source on the unit interval or square."""
    if case not in CASES:
        raise ValueError(f"Unknown case: {case}")
    if (case == "variable-2d") != (y is not None):
        raise ValueError("Supply y for variable-2d only")

    coords = {"x": x} if y is None else {"x": x, "y": y}
    for axis, value in coords.items():
        if not math.isfinite(value) or not 0.0 <= value <= 1.0:
            raise ValueError(f"{axis} must be finite and in [0, 1]")
    if not math.isfinite(time) or time < 0.0:
        raise ValueError("time must be finite and nonnegative")
    if not math.isfinite(alpha0) or alpha0 <= 0.0:
        raise ValueError("alpha0 must be finite and positive")

    if case == "decay-1d":
        alpha = alpha0
        amplitude = math.exp(-math.pi**2 * (alpha * time))
        # Use symmetry to retain the exact zeros at the ends and mid-plane.
        u = amplitude * math.sin(math.pi * min(x, 1 - x))
        flux = {"x": alpha * (amplitude * math.pi * math.sin(math.pi * (x - 0.5)))}
        source = 0.0
    else:
        amplitude = math.exp(-time)
        alpha = alpha0 * (1 + x + 2 * y)
        u = amplitude * (1 + x**4 + 2 * y**3 + x * y)
        ux = amplitude * (4 * x**3 + y)
        uy = amplitude * (6 * y**2 + x)
        laplacian = amplitude * (12 * x**2 + 12 * y)
        # The coefficient gradient contributes alpha0 * (ux + 2 * uy).
        source = -u - alpha * laplacian - alpha0 * (ux + 2 * uy)
        flux = {"x": -alpha * ux, "y": -alpha * uy}

    if not all(math.isfinite(v) for v in (u, alpha, source, *flux.values())):
        raise ValueError("Parameters exceed the finite range of the reference data")

    # At a corner the two faces need separate normal components.
    outward = {}
    for axis, value in coords.items():
        if value == 0.0:
            outward[f"{axis}_min"] = -flux[axis]
        elif value == 1.0:
            outward[f"{axis}_max"] = flux[axis]
    return {"u": u, "alpha": alpha, "source": source, "flux": flux, "outward_flux": outward}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Keep argument and domain errors in the same JSON envelope.
        raise ValueError(message)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--x", required=True, type=float, help="Coordinate in [0, 1]")
    parser.add_argument("--y", type=float, help="Second coordinate, required only for variable-2d")
    parser.add_argument("--time", type=float, default=0.0, help="Nonnegative time (default: 0)")
    parser.add_argument("--alpha0", type=float, default=1.0, help="Positive diffusivity scale (default: 1)")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON")
    try:
        inputs = vars(parser.parse_args(argv))
        as_json = inputs.pop("json")
        result = compute(**inputs)
    except (ValueError, ArithmeticError) as exc:
        if "--json" in argv:
            print(json.dumps({"error": str(exc)}))
        else:
            print(str(exc), file=sys.stderr)
        return 2 if isinstance(exc, ValueError) else 1

    if as_json:
        notes = ["u_t = div(alpha grad u) + source", "flux = -alpha grad u", "outward_flux = flux dot n"]
        print(json.dumps({"inputs": inputs, "results": result, "notes": notes}, allow_nan=False))
    else:
        for key, value in result.items():
            print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
