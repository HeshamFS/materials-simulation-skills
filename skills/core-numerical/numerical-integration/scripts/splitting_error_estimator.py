#!/usr/bin/env python3
import argparse
import json
import math
import sys
from typing import Dict


# A split step that needs more substeps than this is not a usable plan.
MAX_SUBSTEPS = 1_000_000_000

def estimate_error(
    dt: float,
    scheme: str,
    commutator_norm: float,
    target_error: float,
) -> Dict[str, object]:
    if not math.isfinite(dt) or dt <= 0:
        raise ValueError("dt must be a positive finite number")
    if not math.isfinite(commutator_norm) or commutator_norm < 0:
        raise ValueError("commutator_norm must be a non-negative finite number")
    if scheme not in {"lie", "strang"}:
        raise ValueError("scheme must be lie or strang")
    if not math.isfinite(target_error) or target_error < 0:
        raise ValueError("target_error must be a non-negative finite number")

    order = 1 if scheme == "lie" else 2
    try:
        error_single = commutator_norm * (dt ** (order + 1))
    except OverflowError:
        error_single = math.inf
    if not math.isfinite(error_single):
        raise ValueError("splitting error is outside the floating-point range; check dt and commutator_norm")
    error_est = error_single

    substeps = 1
    dt_effective = dt
    if target_error > 0 and error_est > target_error:
        # n substeps of dt/n each commit C*(dt/n)^(p+1), and those local errors
        # ADD UP over the interval dt: total = C*dt^(p+1) / n^p. So n follows
        # from the global order p, not from the local order p+1.
        needed = (error_single / target_error) ** (1.0 / order)
        if not math.isfinite(needed) or needed > MAX_SUBSTEPS:
            raise ValueError(
                f"target_error needs more than {MAX_SUBSTEPS} substeps; "
                "use a smaller dt, a higher-order splitting, or a looser target"
            )
        substeps = max(int(math.ceil(needed * (1.0 - 1e-12))), 1)
        dt_effective = dt / substeps
        error_est = error_single / substeps ** order

    return {
        "scheme": scheme,
        "order": order,
        "error_estimate": error_est,
        "dt_effective": dt_effective,
        "substeps": substeps,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Estimate operator splitting error and suggest substeps.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--dt", type=float, required=True, help="Base time step")
    parser.add_argument(
        "--scheme",
        choices=["lie", "strang"],
        default="strang",
        help="Splitting scheme",
    )
    parser.add_argument(
        "--commutator-norm",
        type=float,
        required=True,
        help="Estimated commutator norm",
    )
    parser.add_argument(
        "--target-error",
        type=float,
        default=0.0,
        help="Target splitting error (optional)",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        result = estimate_error(
            dt=args.dt,
            scheme=args.scheme,
            commutator_norm=args.commutator_norm,
            target_error=args.target_error,
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
    except ArithmeticError as exc:
        print(f"Inputs are outside the floating-point range: {exc}", file=sys.stderr)
        sys.exit(2)

    payload = {
        "inputs": {
            "dt": args.dt,
            "scheme": args.scheme,
            "commutator_norm": args.commutator_norm,
            "target_error": args.target_error,
        },
        "results": result,
    }

    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return

    print("Splitting error estimate")
    print(f"  scheme: {result['scheme']}")
    print(f"  order: {result['order']}")
    print(f"  error_estimate: {result['error_estimate']:.6g}")
    print(f"  dt_effective: {result['dt_effective']:.6g}")
    print(f"  substeps: {result['substeps']}")


if __name__ == "__main__":
    main()
