#!/usr/bin/env python3
import argparse
import json
import os
import re
import sys
from typing import Dict, List

# Maximum log file size to parse (500 MB), matching the SKILL.md Security section.
MAX_LOG_BYTES = 500 * 1024 * 1024


PATTERNS = [
    # Left-boundary-anchored so domain words ("nanometer", "information",
    # "infrastructure", "financial") do NOT trigger a false numerical blow-up,
    # while genuine variants ("NaN", "NaNs", "infinity", "overflow") still match.
    # Aligns with references/log_patterns.md NaN/Inf detection.
    (re.compile(r"(?<![A-Za-z])nan(?:s)?(?![A-Za-z])"
                # "inf" is also part of norm names (L_inf, inf-norm), which are healthy output.
                r"|(?<![A-Za-z_])inf(?:inity)?(?![A-Za-z]|[-_ ]*norm)"
                r"|(?<![A-Za-z])overflow(?![A-Za-z])", re.IGNORECASE),
     "Numerical blow-up", "Reduce dt, tighten tolerances, or increase damping."),
    # Genuine convergence/divergence failures only. The bare token "residual"
    # was removed because it appears in virtually every healthy solver log.
    # Aligns with references/log_patterns.md divergence + convergence patterns.
    # The words must report an event: "divergence-free velocity", "max divergence:
    # 1e-12", "exploring" and the setting "max_iter = 100" are not failures.
    (re.compile(r"diverg(?:ed|es|ing)(?![A-Za-z])"
                r"|divergence(?!\s*[-_]?\s*(?:free|of|theorem|error|clean|constraint)|\s*[:=(])"
                r"|\bexplo(?:d|sion)|did not converge|not converged|failed to converge"
                r"|max\w*[ _-]?iter[^\n=]*(?:reach|exceed|hit)"
                r"|(?:reach|exceed|hit)[^\n=]*max\w*[ _-]?iter|stagnat", re.IGNORECASE),
     "Convergence failure", "Check solver/preconditioner settings and matrix conditioning."),
    (re.compile(r"out of memory|allocation failed", re.IGNORECASE),
     "Memory exhaustion", "Reduce resolution or enable out-of-core options."),
    (re.compile(r"disk full|permission denied", re.IGNORECASE),
     "I/O error", "Check disk space and permissions."),
]


def diagnose(log_text: str) -> Dict[str, object]:
    causes: List[str] = []
    fixes: List[str] = []
    for pattern, cause, fix in PATTERNS:
        if pattern.search(log_text):
            causes.append(cause)
            fixes.append(fix)
    if not causes:
        causes.append("Unknown")
        fixes.append("Inspect logs manually and review recent parameter changes.")
    return {"probable_causes": causes, "recommended_fixes": fixes}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Diagnose failed simulations from logs.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--log", required=True, help="Path to log file")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        size = os.path.getsize(args.log)
        if size > MAX_LOG_BYTES:
            print(
                f"Log file too large: {size} bytes exceeds {MAX_LOG_BYTES} byte cap.",
                file=sys.stderr,
            )
            sys.exit(2)
        with open(args.log, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        result = diagnose(text)
    except OSError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)

    payload = {"inputs": {"log": args.log}, "results": result}

    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return

    print("Failure diagnosis")
    for cause, fix in zip(result["probable_causes"], result["recommended_fixes"]):
        print(f"  cause: {cause}")
        print(f"  fix: {fix}")


if __name__ == "__main__":
    main()
