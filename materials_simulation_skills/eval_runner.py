"""Deterministic evaluation runner for Materials Simulation Skills.

This is the *mechanical* grading layer described by the Agent Skills evaluation
spec (https://agentskills.io/skill-creation/evaluating-skills): "For assertions
that can be checked by code ... use a verification script -- scripts are more
reliable than LLM judgment for mechanical checks and reusable across iterations."

It executes the optional ``script_checks`` block that a skill's
``evals/evals.json`` may attach to each eval case, runs the named script with the
given arguments, and grades the parsed ``--json`` output against a list of
assertions. This catches the largest class of skill defects found in the audit
(documentation/number drift between SKILL.md and the scripts) and guards against
regression, without needing an LLM or network access -- so it runs in CI.

The companion LLM-judge layer (running each eval prompt with vs. without the
skill and grading the natural-language ``assertions``) is intentionally NOT here;
it requires an agent runtime and is opt-in. See ROADMAP.md.

``script_checks`` schema (all keys optional except ``cmd`` and ``assert``)::

    "script_checks": [
      {
        "description": "human-readable label",
        "cmd": ["scripts/cfl_checker.py", "--dx", "0.01", ..., "--json"],
        "expect_exit": 0,
        "assert": [
          {"path": "metrics.fourier", "op": "approx", "value": 1e-4, "rel_tol": 1e-6},
          {"path": "stable", "op": "eq", "value": true}
        ]
      }
    ]

``cmd[0]`` is resolved relative to the skill directory (keeping evals portable).
``path`` is a dotted path into the JSON output; list indices are integers.
Supported ``op`` values: eq, ne, approx, gt, ge, lt, le, contains, in, type,
exists, truthy, falsy.
"""
from __future__ import annotations

import concurrent.futures
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from .skill_utils import find_repo_root, iter_skill_dirs


class CheckError(RuntimeError):
    """Raised for a malformed script_checks definition."""


def _resolve_path(obj: Any, dotted: str) -> Any:
    """Walk a dotted path into nested dicts/lists. Raises KeyError if absent."""
    cur = obj
    for part in dotted.split("."):
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError) as exc:
                raise KeyError(dotted) from exc
        elif isinstance(cur, dict):
            if part not in cur:
                raise KeyError(dotted)
            cur = cur[part]
        else:
            raise KeyError(dotted)
    return cur


_NUMERIC_OPS = {"gt", "ge", "lt", "le"}


def _grade_assertion(parsed: Any, spec: dict) -> tuple[bool, str]:
    """Evaluate one assertion against the parsed JSON. Returns (passed, evidence)."""
    if "path" not in spec:
        raise CheckError(f"assertion missing 'path': {spec!r}")
    path = spec["path"]
    op = spec.get("op", "eq")

    if op == "exists":
        try:
            _resolve_path(parsed, path)
            return True, f"{path} exists"
        except KeyError:
            return False, f"{path} is absent"

    try:
        actual = _resolve_path(parsed, path)
    except KeyError:
        return False, f"{path} not found in output"

    if op in ("truthy", "falsy"):
        ok = bool(actual) if op == "truthy" else not bool(actual)
        return ok, f"{path}={actual!r} is {'truthy' if bool(actual) else 'falsy'}"

    if op not in ("type",) and "value" not in spec:
        raise CheckError(f"assertion op '{op}' requires 'value': {spec!r}")
    expected = spec.get("value")

    try:
        if op == "eq":
            ok = actual == expected
        elif op == "ne":
            ok = actual != expected
        elif op == "approx":
            ok = math.isclose(
                float(actual), float(expected),
                rel_tol=float(spec.get("rel_tol", 1e-6)),
                abs_tol=float(spec.get("abs_tol", 0.0)),
            )
        elif op in _NUMERIC_OPS:
            a, e = float(actual), float(expected)
            ok = {"gt": a > e, "ge": a >= e, "lt": a < e, "le": a <= e}[op]
        elif op == "contains":
            ok = expected in actual  # substring or membership
        elif op == "in":
            ok = actual in expected
        elif op == "type":
            type_map = {
                "number": (int, float), "int": int, "float": float,
                "str": str, "bool": bool, "list": list, "dict": dict,
                "null": type(None),
            }
            want = type_map.get(str(expected))
            if want is None:
                raise CheckError(f"unknown type {expected!r}")
            # bool is a subclass of int; treat distinctly
            if expected == "number":
                ok = isinstance(actual, (int, float)) and not isinstance(actual, bool)
            elif expected == "int":
                ok = isinstance(actual, int) and not isinstance(actual, bool)
            else:
                ok = isinstance(actual, want)
        else:
            raise CheckError(f"unknown op {op!r}")
    except (TypeError, ValueError) as exc:
        return False, f"{path}={actual!r} could not be compared ({op} {expected!r}): {exc}"

    return ok, f"{path}={actual!r} {op} {expected!r}"


def _run_one_check(skill_dir: Path, check: dict) -> dict:
    """Run a single script_check and grade its assertions."""
    cmd = check.get("cmd")
    if not cmd or not isinstance(cmd, list):
        raise CheckError(f"script_check missing list 'cmd': {check!r}")
    asserts = check.get("assert", [])
    if not isinstance(asserts, list):
        raise CheckError(f"script_check 'assert' must be a list: {check!r}")

    skill_root = skill_dir.resolve()
    script = (skill_root / cmd[0]).resolve()
    expect_exit = int(check.get("expect_exit", 0))
    timeout = int(check.get("timeout", 60))
    record: dict[str, Any] = {
        "description": check.get("description", " ".join(str(c) for c in cmd)),
        "cmd": cmd,
        "passed": False,
        "exit_code": None,
        "assertions": [],
        "error": None,
    }

    if not script.is_relative_to(skill_root):
        record["error"] = f"script escapes skill directory: {cmd[0]}"
        return record
    if not script.is_file():
        record["error"] = f"script not found: {cmd[0]}"
        return record

    try:
        proc = subprocess.run(
            [sys.executable, str(script), *[str(a) for a in cmd[1:]]],
            cwd=skill_root, capture_output=True, text=True, check=False, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        record["error"] = f"timed out after {timeout}s"
        return record
    record["exit_code"] = proc.returncode
    exit_ok = proc.returncode == expect_exit
    if not exit_ok:
        record["error"] = (
            f"exit {proc.returncode} != expected {expect_exit}; "
            f"stderr: {proc.stderr.strip()[:300]}"
        )

    parsed = None
    if proc.stdout.strip() and (asserts or expect_exit == 0):
        try:
            parsed = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            record["error"] = (record["error"] or "") + f" | invalid JSON: {exc}"

    all_ok = exit_ok and (parsed is not None or not asserts)
    for spec in asserts:
        if parsed is None:
            record["assertions"].append({"assert": spec, "passed": False, "evidence": "no JSON output to grade"})
            all_ok = False
            continue
        ok, evidence = _grade_assertion(parsed, spec)
        record["assertions"].append({"assert": spec, "passed": ok, "evidence": evidence})
        all_ok = all_ok and ok

    record["passed"] = all_ok
    return record


def _eval_one_skill(skill_dir: Path) -> dict[str, Any]:
    """Run all script_checks for a single skill sequentially (safe for per-skill scratch files)."""
    eval_path = skill_dir / "evals" / "evals.json"
    counts = {
        "cases_with_checks": 0,
        "cases_without_checks": 0,
        "checks": 0,
        "checks_passed": 0,
        "assertions": 0,
        "assertions_passed": 0,
    }
    if not eval_path.exists():
        return {"skill": skill_dir.name, "cases": [], "counts": counts, "any_fail": False}

    data = json.loads(eval_path.read_text(encoding="utf-8"))
    cases = data.get("evals", [])
    case_records: list[dict] = []
    any_fail = False
    for case in cases:
        checks = case.get("script_checks") or []
        if not checks:
            counts["cases_without_checks"] += 1
            continue
        counts["cases_with_checks"] += 1
        check_records = []
        for check in checks:
            rec = _run_one_check(skill_dir, check)
            check_records.append(rec)
            counts["checks"] += 1
            counts["checks_passed"] += int(rec["passed"])
            counts["assertions"] += len(rec["assertions"])
            counts["assertions_passed"] += sum(a["passed"] for a in rec["assertions"])
            if not rec["passed"]:
                any_fail = True
        case_records.append({"id": case.get("id"), "checks": check_records})
    return {"skill": skill_dir.name, "cases": case_records, "counts": counts, "any_fail": any_fail}


def run_eval_checks(
    root: Path | None = None,
    skill_name: str | None = None,
    max_workers: int | None = None,
) -> dict:
    """Run all ``script_checks`` across skills (or one skill).

    Executes skills in parallel (keeping checks within each skill sequential so
    intra-skill scratch outputs never race) and returns results in deterministic
    skill order. ``ok`` is False if any check failed (CI gate).
    """
    root = find_repo_root(root)
    skill_dirs = [
        d for d in iter_skill_dirs(root)
        if not skill_name or d.name == skill_name
    ]
    totals = {
        "skills_with_checks": 0,
        "cases_with_checks": 0,
        "cases_without_checks": 0,
        "checks": 0,
        "checks_passed": 0,
        "assertions": 0,
        "assertions_passed": 0,
    }
    if skill_name and not skill_dirs:
        return {"ok": False, "error": f"Unknown skill: {skill_name}", "summary": totals, "skills": []}

    workers = max_workers if max_workers is not None else min(8, max(1, os.cpu_count() or 4))
    if workers < 1:
        raise ValueError("max_workers must be >= 1")

    if workers == 1 or len(skill_dirs) <= 1:
        per_skill = [_eval_one_skill(d) for d in skill_dirs]
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, len(skill_dirs))) as pool:
            per_skill = list(pool.map(_eval_one_skill, skill_dirs))

    skills_out: list[dict] = []
    any_fail = False
    for res in per_skill:
        c = res["counts"]
        totals["cases_with_checks"] += c["cases_with_checks"]
        totals["cases_without_checks"] += c["cases_without_checks"]
        totals["checks"] += c["checks"]
        totals["checks_passed"] += c["checks_passed"]
        totals["assertions"] += c["assertions"]
        totals["assertions_passed"] += c["assertions_passed"]
        if res["cases"]:
            totals["skills_with_checks"] += 1
            skills_out.append({"skill": res["skill"], "cases": res["cases"]})
        if res["any_fail"]:
            any_fail = True

    return {"ok": not any_fail, "summary": totals, "skills": skills_out}
