#!/usr/bin/env python3
"""Generate site/data.js, the content of the website.

  python tools/build_site.py    # write site/data.js, then open site/index.html

The Pages workflow runs this on every merge, so site/data.js is not committed.
Everything comes from skills_index.json, the skills' eval cases and
site/config.json. Example outputs are produced by running the real scripts.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
ACRONYMS = {
    "hpc": "HPC",
    "slurm": "SLURM",
    "pbs": "PBS",
    "lsf": "LSF",
    "fair": "FAIR",
    "md": "MD",
    "mms": "MMS",
    "uq": "UQ",
    "dft": "DFT",
}
MAX_EXAMPLES = 3
MAX_LINES = 46


def title(name: str) -> str:
    words = [ACRONYMS.get(w, w) for w in name.split("-")]
    text = " ".join(words)
    return text[0].upper() + text[1:]


def split_description(text: str) -> dict:
    """Split an agent-facing description into what it does and when to use it."""
    text = " ".join(text.split())
    what, _, when = text.partition(" Use when ")
    if not when:
        what, _, when = text.partition(" Use before ")
        when = f"before {when}" if when else ""
    if not when:
        what, _, when = text.partition(" Use as ")
        when = f"as {when}" if when else ""
    when = re.split(r",? even if the user", when)[0].rstrip(" ,.")
    summary, _, detail = what.partition(" \u2014 ")
    detail = detail.replace(" \u2014 ", ", ").strip()
    if detail:
        detail = detail[0].upper() + detail[1:]
    return {
        "summary": summary.rstrip(" .") + ".",
        "detail": detail,
        "when": (when[0].upper() + when[1:] + ".") if when else "",
    }


def script_info(path: Path) -> dict:
    source = path.read_text(encoding="utf-8")
    doc = ast.get_docstring(ast.parse(source)) or ""
    if not doc:
        found = re.search(r'ArgumentParser\(\s*(?:description=)?"([^"]+)"', source)
        doc = found.group(1) if found else ""
    line = doc.strip().split("\n\n")[0].replace("\n", " ").strip()
    line = re.sub(r"^[\w .&/-]{3,60}? (?:-|\u2014) ", "", line).replace(" \u2014 ", ", ")
    return {"name": path.stem, "about": line[:1].upper() + line[1:]}


def shorten(value, depth=0):
    if isinstance(value, dict):
        return {k: shorten(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        kept = [shorten(v, depth + 1) for v in value[:5]]
        return kept + ([f"... {len(value) - 5} more"] if len(value) > 5 else [])
    if isinstance(value, float):
        return float(f"{value:.6g}")
    return value


def run_example(skill_dir: Path, name: str, case: dict, check: dict) -> dict | None:
    cmd = list(check["cmd"])
    with tempfile.TemporaryDirectory() as tmp:
        # Copy the whole category: some skills read a sibling skill's references.
        category = Path(tmp) / skill_dir.parent.name
        shutil.copytree(skill_dir.parent, category)
        work = category / name
        proc = subprocess.run(
            [sys.executable, *cmd], cwd=work, capture_output=True, text=True, check=False, timeout=120
        )
        text = proc.stdout.replace(f"{work}/", "").replace(tmp, "")
    # Dates and generated ids differ on every run.
    text = re.sub(r"campaign_[0-9a-f]{8}", "campaign_1a2b3c4d", text)
    text = re.sub(r"\d{4}-\d\d-\d\dT[\d:.]+(?:Z|[+-]\d\d:\d\d)?", "2026-01-01T00:00:00Z", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if proc.returncode != 0 or not isinstance(data, dict):
        return None
    if set(data) >= {"inputs", "results"}:
        data = data["results"]
    else:
        data = {k: v for k, v in data.items() if k != "inputs"}
    lines = json.dumps(shorten(data), indent=2, ensure_ascii=False).split("\n")
    if len(lines) > MAX_LINES:
        lines = lines[:MAX_LINES] + [f"  ... {len(lines) - MAX_LINES} more lines"]
    return {
        "ask": " ".join(str(case["prompt"]).split()).replace(" \u2014 ", ", "),
        "run": f"mss run {name} {Path(cmd[0]).stem} -- {shlex.join(cmd[1:])}",
        "out": "\n".join(lines),
    }


def examples(skill_dir: Path, name: str) -> list:
    path = skill_dir / "evals" / "evals.json"
    if not path.exists():
        return []
    found = []
    for case in json.loads(path.read_text(encoding="utf-8")).get("evals", []):
        for check in (case.get("script_checks") or [])[:1]:
            item = run_example(skill_dir, name, case, check)
            if item:
                found.append(item)
        if len(found) == MAX_EXAMPLES:
            break
    return found


def build() -> str:
    index = json.loads((ROOT / "skills_index.json").read_text(encoding="utf-8"))
    config = json.loads((SITE / "config.json").read_text(encoding="utf-8"))
    hidden = set(config["hidden"])
    skills = []
    for s in index["skills"]:
        if s["name"] in hidden:
            continue
        folder = ROOT / s["path"]
        skills.append({
            "id": s["name"],
            "title": title(s["name"]),
            "cat": s["category"],
            "path": s["path"],
            **split_description(s["description"]),
            "blurb": config["blurbs"].get(s["name"], ""),
            "version": s["version"],
            "checks": s["deterministic_checks"],
            "evals": s["eval_cases"],
            "standards": [x.replace(" \u2014 ", ", ") for x in s["standards"]],
            "needs": [d for d in s["depends_on"] if d not in hidden],
            "scripts": [script_info(p) for p in sorted((folder / "scripts").glob("*.py"))],
            "examples": examples(folder, s["name"]),
        })
    known = {c["id"] for c in config["categories"]}
    categories = config["categories"] + [
        {"id": c, "label": title(c)} for c in sorted({s["cat"] for s in skills} - known)
    ]
    bundles = [
        {"id": b["name"], "kind": b["kind"], "about": b["description"],
         "skills": [n for n in b["skills"] if n not in hidden]}
        for b in index["bundles"]
    ]
    data = {
        "repo": index["repository"],
        "categories": [c for c in categories if any(s["cat"] == c["id"] for s in skills)],
        "skills": skills,
        "bundles": [b for b in bundles if b["skills"]],
        "planned": config["planned"],
    }
    return ("// Generated by tools/build_site.py. Do not edit.\nwindow.SITE = "
            + json.dumps(data, indent=1, ensure_ascii=False) + ";\n")


def main() -> int:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    text = build()
    (SITE / "data.js").write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote site/data.js ({len(text) // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
