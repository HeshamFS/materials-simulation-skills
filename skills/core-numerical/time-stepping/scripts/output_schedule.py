#!/usr/bin/env python3
import argparse
import json
import math
import sys
from typing import Dict, List


def schedule_outputs(t_start: float, t_end: float, interval: float, max_outputs: int) -> Dict[str, object]:
    for name, value in (("t_start", t_start), ("t_end", t_end), ("interval", interval)):
        if not math.isfinite(value):
            raise ValueError(f"{name} must be a finite number")
    if t_end <= t_start:
        raise ValueError("t_end must be greater than t_start")
    if interval <= 0:
        raise ValueError("interval must be positive")
    if max_outputs <= 0:
        raise ValueError("max_outputs must be positive")

    # Generate by index to avoid accumulated float drift from repeated += interval.
    span = t_end - t_start
    intervals = span / interval
    if not math.isfinite(intervals):
        raise ValueError("interval is too small for the requested time span")
    # The tolerance is a fraction of ONE interval, so it behaves the same for
    # nanosecond and gigasecond schedules. The second term covers the rounding
    # of t_start/t_end themselves when they are large compared with interval.
    rounding = 4.0 * sys.float_info.epsilon * max(abs(t_start), abs(t_end)) / interval
    tol = min(1e-9 + rounding, 0.1)
    requested = int(math.floor(intervals + tol)) + 1
    n = min(requested, max_outputs)
    times: List[float] = [t_start + i * interval for i in range(n)]
    # Snap the final point to t_end when it is within tolerance (endpoint inclusive).
    if times and n == requested and abs(intervals - (n - 1)) <= tol:
        times[-1] = t_end

    warnings: List[str] = []
    if n < requested:
        warnings.append(
            f"Schedule truncated: {requested} outputs requested but max_outputs is "
            f"{max_outputs}; the last output is at {times[-1]:.6g}, before t_end "
            f"{t_end:.6g}. Increase interval or max_outputs."
        )

    return {
        "interval": interval,
        "count": len(times),
        "output_times": times,
        "truncated": n < requested,
        "warnings": warnings,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate output schedule for a run.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--t-start", type=float, required=True, help="Start time")
    parser.add_argument("--t-end", type=float, required=True, help="End time")
    parser.add_argument("--interval", type=float, required=True, help="Output interval")
    parser.add_argument(
        "--max-outputs",
        type=int,
        default=10000,
        help="Maximum outputs to emit",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        result = schedule_outputs(args.t_start, args.t_end, args.interval, args.max_outputs)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
    except ArithmeticError as exc:
        print(f"Inputs are outside the floating-point range: {exc}", file=sys.stderr)
        sys.exit(2)

    payload = {
        "inputs": {
            "t_start": args.t_start,
            "t_end": args.t_end,
            "interval": args.interval,
            "max_outputs": args.max_outputs,
        },
        "results": result,
    }

    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return

    print("Output schedule")
    print(f"  interval: {result['interval']:.6g}")
    print(f"  count: {result['count']}")
    if result["output_times"]:
        print(f"  first: {result['output_times'][0]:.6g}")
        print(f"  last: {result['output_times'][-1]:.6g}")
    for warning in result["warnings"]:
        print(f"  warning: {warning}")


if __name__ == "__main__":
    main()
