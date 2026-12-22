from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .eval_runner import run_eval_checks
from .scientific_explanations import TOOLS as EXPLAIN_TOOLS, explain as explain_tool_output
from .skill_index import build_index, resolve_bundle
from .skill_utils import (
    collect_metrics,
    find_repo_root,
    install_skills,
    load_skill_records,
    run_skill_script,
    validate_skills,
)


def _print_json(payload: object) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def _cmd_list(args: argparse.Namespace) -> int:
    root = find_repo_root(Path.cwd(), own_checkout_only=True)
    records = load_skill_records(root)
    payload = [
        {
            "name": record.name,
            "category": record.category,
            "path": record.path.relative_to(root).as_posix(),
            "description": record.description,
        }
        for record in records
    ]
    if args.json:
        _print_json(payload)
    else:
        for record in payload:
            print(f"{record['category']}/{record['name']}: {record['description']}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    root = find_repo_root(Path.cwd())
    result = validate_skills(root, skill_name=args.skill)
    if args.json:
        _print_json(result)
    else:
        for error in result["errors"]:
            print(f"ERROR: {error}", file=sys.stderr)
        for warning in result["warnings"]:
            print(f"WARNING: {warning}", file=sys.stderr)
        print(f"Validated {result['summary']['skills']} skills")
    return 0 if result["ok"] else 1


def _cmd_eval(args: argparse.Namespace) -> int:
    root = find_repo_root(Path.cwd())
    result = run_eval_checks(root, skill_name=args.skill, max_workers=args.workers)
    if args.json:
        _print_json(result)
        return 0 if result["ok"] else 1
    s = result["summary"]
    if "error" in result:
        print(f"ERROR: {result['error']}", file=sys.stderr)
        return 1
    for skill in result["skills"]:
        for case in skill["cases"]:
            for check in case["checks"]:
                status = "PASS" if check["passed"] else "FAIL"
                print(f"[{status}] {skill['skill']} (eval {case['id']}): {check['description']}")
                if not check["passed"]:
                    if check.get("error"):
                        print(f"         {check['error']}", file=sys.stderr)
                    for a in check["assertions"]:
                        if not a["passed"]:
                            print(f"         x {a['evidence']}", file=sys.stderr)
    print(
        f"\n{s['checks_passed']}/{s['checks']} script-checks passed "
        f"({s['assertions_passed']}/{s['assertions']} assertions) across "
        f"{s['skills_with_checks']} skills; "
        f"{s['cases_without_checks']} eval cases have no script_checks (LLM-judge only)."
    )
    return 0 if result["ok"] else 1


def _cmd_metrics(args: argparse.Namespace) -> int:
    root = find_repo_root(Path.cwd())
    _print_json(collect_metrics(root, include_tests=args.include_tests))
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    cwd = Path.cwd()
    root = find_repo_root(cwd, own_checkout_only=True)
    script_args = list(args.script_args)
    if script_args and script_args[0] == "--":
        script_args = script_args[1:]
    return run_skill_script(root, args.skill_name, args.script_name, script_args, cwd=cwd)


def _cmd_index(args: argparse.Namespace) -> int:
    root = find_repo_root(Path.cwd(), own_checkout_only=True)
    index = build_index(root)
    if args.json:
        _print_json(index)
    else:
        s = index["summary"]
        print(f"{s['skills']} skills | {s['scripts']} scripts | "
              f"{s['deterministic_checks']} deterministic checks | "
              f"{s['eval_coverage'] * 100:.0f}% eval coverage | {len(index['bundles'])} bundles")
    return 0


def _cmd_bundles(args: argparse.Namespace) -> int:
    root = find_repo_root(Path.cwd(), own_checkout_only=True)
    bundles = build_index(root)["bundles"]
    if args.json:
        _print_json(bundles)
    else:
        for b in bundles:
            print(f"{b['name']} ({b['kind']}, {len(b['skills'])} skills): {b['description']}")
    return 0


def _cmd_install(args: argparse.Namespace) -> int:
    cwd = Path.cwd()
    root = find_repo_root(cwd, own_checkout_only=True)
    bundle_skills = resolve_bundle(root, args.bundle) if args.bundle else None
    installed = install_skills(
        root=root,
        agent=args.agent,
        scope=args.scope,
        skill_name=args.skill,
        install_all=args.all,
        dest=Path(args.dest) if args.dest else None,
        force=args.force,
        bundle_skills=bundle_skills,
        project_root=cwd,
    )
    if args.json:
        _print_json({"installed": [str(path) for path in installed]})
    else:
        for path in installed:
            print(path)
    return 0


def _cmd_explain(args: argparse.Namespace) -> int:
    payload = json.load(sys.stdin)
    result = explain_tool_output(args.tool, payload)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mss", description="Materials Simulation Skills helper CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    list_parser = sub.add_parser("list", help="List bundled skills")
    list_parser.add_argument("--json", action="store_true", help="Emit JSON")
    list_parser.set_defaults(func=_cmd_list)

    validate_parser = sub.add_parser("validate", help="Validate skill metadata and quality gates")
    validate_parser.add_argument("--skill", help="Validate one skill by name")
    validate_parser.add_argument("--json", action="store_true", help="Emit JSON")
    validate_parser.set_defaults(func=_cmd_validate)

    metrics_parser = sub.add_parser("metrics", help="Compute repository metrics")
    metrics_parser.add_argument("--include-tests", action="store_true", help="Run pytest collection")
    metrics_parser.set_defaults(func=_cmd_metrics)

    eval_parser = sub.add_parser("eval", help="Run deterministic script_checks from skill evals")
    eval_parser.add_argument("--skill", help="Evaluate one skill by name")
    eval_parser.add_argument("--workers", type=int, default=None, help="Parallel skill workers (default: auto)")
    eval_parser.add_argument("--json", action="store_true", help="Emit JSON")
    eval_parser.set_defaults(func=_cmd_eval)

    run_parser = sub.add_parser("run", help="Run a skill script")
    run_parser.add_argument("skill_name")
    run_parser.add_argument("script_name")
    run_parser.add_argument("script_args", nargs=argparse.REMAINDER)
    run_parser.set_defaults(func=_cmd_run)

    index_parser = sub.add_parser("index", help="Show the machine-readable skill index summary")
    index_parser.add_argument("--json", action="store_true", help="Emit the full index JSON")
    index_parser.set_defaults(func=_cmd_index)

    bundles_parser = sub.add_parser("bundles", help="List installable skill bundles")
    bundles_parser.add_argument("--json", action="store_true", help="Emit JSON")
    bundles_parser.set_defaults(func=_cmd_bundles)

    install_parser = sub.add_parser("install", help="Copy skills into an agent skill directory")
    install_parser.add_argument(
        "--agent",
        choices=["codex", "claude", "antigravity", "gemini", "copilot", "cursor", "amp", "opencode", "grok"],
        required=True,
    )
    install_parser.add_argument("--scope", choices=["user", "project"], default="user")
    target_group = install_parser.add_mutually_exclusive_group(required=True)
    target_group.add_argument("--skill", help="Skill name to install")
    target_group.add_argument("--bundle", help="Bundle name to install (see `mss bundles`)")
    target_group.add_argument("--all", action="store_true", help="Install all skills")
    install_parser.add_argument("--dest", help="Override destination directory")
    install_parser.add_argument("--force", action="store_true", help="Replace existing destination")
    install_parser.add_argument("--json", action="store_true", help="Emit JSON")
    install_parser.set_defaults(func=_cmd_install)

    explain_parser = sub.add_parser("explain", help="Render deterministic explanation from trusted tool JSON on stdin")
    explain_parser.add_argument("--tool", choices=EXPLAIN_TOOLS, required=True)
    explain_parser.set_defaults(func=_cmd_explain)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        print(f"mss: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
