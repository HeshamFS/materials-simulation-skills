from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SKILL_ROOT = "skills"
MAX_INSTALL_SKILL_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

# Agent Skills spec name rule: 1-64 chars, lowercase alnum + hyphen, no leading/
# trailing hyphen (consecutive hyphens are rejected separately).
SPEC_NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?$")

# Materials Simulation Skill Protocol: standardized ## Security subsections
# (see docs/PROTOCOL.md).
SECURITY_SUBSECTIONS = ("Input Validation", "File Access", "Tool Restrictions", "Safety Measures")


@dataclass(frozen=True)
class SkillRecord:
    name: str
    category: str
    path: Path
    description: str
    depends_on: tuple[str, ...] = ()


_PROJECT_NAME_RE = re.compile(r"^name\s*=\s*[\"']materials-simulation-skills[\"']", re.M)


def _is_this_project(candidate: Path) -> bool:
    """True if the directory is a checkout of materials-simulation-skills itself."""
    try:
        text = (candidate / "pyproject.toml").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return bool(_PROJECT_NAME_RE.search(text))


def find_repo_root(start: Path | None = None, own_checkout_only: bool = False) -> Path:
    """Find a repository or installed package root containing the skills directory.

    With ``own_checkout_only`` the search around ``start`` accepts only a checkout
    of this project. ``mss list/run/install`` use it so that running them inside
    some other project that happens to have a ``skills/`` folder still serves the
    bundled skills.
    """
    start = (start or Path.cwd()).resolve()
    candidates = [start, *start.parents]
    if own_checkout_only:
        candidates = [c for c in candidates if _is_this_project(c)]
    package_dir = Path(__file__).resolve().parent
    package_root = package_dir.parent
    candidates.extend([package_dir / "_bundled", package_root, *package_root.parents])
    for candidate in candidates:
        skills_dir = candidate / SKILL_ROOT
        if skills_dir.is_dir() and ((candidate / "pyproject.toml").exists() or (skills_dir / "__init__.py").exists()):
            return candidate
    raise FileNotFoundError("Could not find repository or package root with skills/")


def iter_skill_dirs(root: Path) -> list[Path]:
    skill_dirs: list[Path] = []
    for path in sorted((root / SKILL_ROOT).rglob("SKILL.md")):
        skill_dirs.append(path.parent)
    return skill_dirs


def _frontmatter_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError("missing opening frontmatter delimiter")
    try:
        return text.split("\n---\n", 1)[0].split("\n", 1)[1]
    except IndexError as exc:
        raise ValueError("missing closing frontmatter delimiter") from exc


def _parse_frontmatter(path: Path) -> dict[str, Any]:
    lines = _frontmatter_text(path).splitlines()
    parsed: dict[str, Any] = {"metadata": False}
    for index, line in enumerate(lines):
        if line.startswith("name:"):
            parsed["name"] = line.split(":", 1)[1].strip().strip('"').strip("'")
        elif line.startswith("description:"):
            value = line.split(":", 1)[1].strip()
            if value in {">", "|", ">-", "|-"}:
                desc_lines: list[str] = []
                for next_line in lines[index + 1 :]:
                    if next_line and not next_line.startswith(" ") and ":" in next_line:
                        break
                    stripped = next_line.strip()
                    if stripped:
                        desc_lines.append(stripped)
                parsed["description"] = " ".join(desc_lines)
            else:
                parsed["description"] = value.strip('"').strip("'")
        elif line.startswith("metadata:"):
            parsed["metadata"] = True
    return parsed


def frontmatter_allowed_tools(skill_dir: Path) -> list[str]:
    """Extract ``allowed-tools`` from SKILL.md frontmatter (inline or YAML block list)."""
    fm = _frontmatter_text(skill_dir / "SKILL.md")
    lines = fm.splitlines()
    for idx, line in enumerate(lines):
        if not line.startswith("allowed-tools:"):
            continue
        rest = line.split(":", 1)[1].strip()
        if rest:
            if rest.startswith("[") and rest.endswith("]"):
                rest = rest[1:-1]
            # Support comma-separated ("Read, Bash") and space-separated ("Read Bash")
            raw_tokens = rest.split(",") if "," in rest else rest.split()
            return [t.strip().strip('"').strip("'") for t in raw_tokens if t.strip().strip('"').strip("'")]
        out: list[str] = []
        for next_line in lines[idx + 1 :]:
            item = re.match(r"^\s+-\s*(.+?)\s*$", next_line)
            if item:
                val = item.group(1).strip().strip('"').strip("'")
                if val:
                    out.append(val)
            elif next_line.strip():
                break
        return out
    return []


def frontmatter_security_tier(skill_dir: Path) -> str:
    """Extract ``metadata.security_tier`` from SKILL.md frontmatter."""
    fm = _frontmatter_text(skill_dir / "SKILL.md")
    for line in fm.splitlines():
        m = re.match(r"^\s+security_tier:\s*(.+?)\s*$", line)
        if m:
            return m.group(1).strip().strip('"').strip("'").lower()
    return ""


def expected_security_tier(allowed_tools: list[str]) -> str:
    """Derive the protocol security tier from a skill's allowed-tools list."""
    tools = set(allowed_tools)
    if "Bash" in tools:
        return "high"
    if "Write" in tools:
        return "medium"
    return "low"


def _frontmatter_list(skill_dir: Path, key: str) -> list[str]:
    """Extract a YAML list under ``metadata.<key>`` (inline flow or block style)."""
    fm = _frontmatter_text(skill_dir / "SKILL.md")
    out: list[str] = []
    in_block = False
    for line in fm.splitlines():
        flow = re.match(rf"^\s*{re.escape(key)}:\s*\[(.*)\]\s*$", line)
        if flow:
            for item in flow.group(1).split(","):
                item = item.strip().strip('"').strip("'")
                if item:
                    out.append(item)
            return out
        if re.match(rf"^\s*{re.escape(key)}:\s*$", line):
            in_block = True
            continue
        if in_block:
            item = re.match(r"^\s*-\s*(.+?)\s*$", line)
            if item:
                out.append(item.group(1).strip().strip('"').strip("'"))
            elif line.strip():
                break
    return out


def frontmatter_standards(skill_dir: Path) -> list[str]:
    """Extract the ``metadata.standards`` list from a SKILL.md (no YAML dependency).

    Supports block style (``standards:`` then ``- item`` lines) and inline flow
    style (``standards: ["a", "b"]``). Returns [] if absent.
    """
    return _frontmatter_list(skill_dir, "standards")


def frontmatter_depends_on(skill_dir: Path) -> list[str]:
    """Extract the ``metadata.depends_on`` list of sibling skill names."""
    return _frontmatter_list(skill_dir, "depends_on")


def load_skill_records(root: Path | None = None) -> list[SkillRecord]:
    root = find_repo_root(root)
    records: list[SkillRecord] = []
    for skill_dir in iter_skill_dirs(root):
        frontmatter = _parse_frontmatter(skill_dir / "SKILL.md")
        try:
            category = skill_dir.relative_to(root / SKILL_ROOT).parts[0]
        except IndexError:
            category = ""
        records.append(
            SkillRecord(
                name=str(frontmatter.get("name", skill_dir.name)),
                category=category,
                path=skill_dir,
                description=str(frontmatter.get("description", "")),
                depends_on=tuple(frontmatter_depends_on(skill_dir)),
            )
        )
    return records


def find_skill(root: Path, name: str) -> SkillRecord:
    for record in load_skill_records(root):
        if record.name == name:
            return record
    raise KeyError(f"Unknown skill: {name}")


def collect_metrics(root: Path | None = None, include_tests: bool = False) -> dict[str, int]:
    root = find_repo_root(root)
    skills = iter_skill_dirs(root)
    script_count = sum(1 for skill in skills for _ in (skill / "scripts").glob("*.py"))
    eval_cases = 0
    assertions = 0
    for skill in skills:
        eval_path = skill / "evals" / "evals.json"
        if not eval_path.exists():
            continue
        data = json.loads(eval_path.read_text(encoding="utf-8"))
        for case in data.get("evals", []):
            eval_cases += 1
            assertions += len(case.get("assertions", []))

    metrics = {
        "skills": len(skills),
        "scripts": script_count,
        "eval_cases": eval_cases,
        "assertions": assertions,
    }
    if include_tests:
        metrics["tests"] = collect_pytest_count(root)
    return metrics


def collect_pytest_count(root: Path | None = None) -> int:
    root = find_repo_root(root)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    combined = f"{result.stdout}\n{result.stderr}"
    match = re.search(r"collected\s+(\d+)\s+(?:items|tests)", combined)
    if not match:
        match = re.search(r"(\d+)\s+(?:items|tests)\s+collected", combined)
    if not match:
        raise RuntimeError(f"Could not parse pytest collection output:\n{combined}")
    return int(match.group(1))


def validate_skills(root: Path | None = None, skill_name: str | None = None) -> dict[str, Any]:
    root = find_repo_root(root)
    errors: list[str] = []
    warnings: list[str] = []
    all_skill_dirs = iter_skill_dirs(root)
    known_skill_names = {d.name for d in all_skill_dirs}
    selected = []
    for skill_dir in all_skill_dirs:
        if skill_name and skill_dir.name != skill_name:
            continue
        selected.append(skill_dir)
        rel = skill_dir.relative_to(root).as_posix()
        try:
            frontmatter = _parse_frontmatter(skill_dir / "SKILL.md")
        except Exception as exc:  # noqa: BLE001 - validation should report all parse failures.
            errors.append(f"{rel}/SKILL.md: frontmatter parse error: {exc}")
            continue

        name = str(frontmatter.get("name", ""))
        description = str(frontmatter.get("description", ""))
        if not name:
            errors.append(f"{rel}/SKILL.md: missing name")
        if name and name != skill_dir.name:
            errors.append(f"{rel}/SKILL.md: name {name!r} != directory {skill_dir.name!r}")
        if name and (not SPEC_NAME_RE.match(name) or "--" in name):
            errors.append(
                f"{rel}/SKILL.md: name {name!r} violates the Agent Skills spec "
                f"(1-64 chars, lowercase a-z/0-9/-, no leading/trailing/consecutive hyphen)"
            )
        if not description:
            errors.append(f"{rel}/SKILL.md: missing description")
        if len(description) > 1024:
            errors.append(f"{rel}/SKILL.md: description too long ({len(description)} > 1024)")
        if not frontmatter.get("metadata"):
            errors.append(f"{rel}/SKILL.md: missing metadata block")
        if not frontmatter_standards(skill_dir):
            errors.append(
                f"{rel}/SKILL.md: missing metadata.standards "
                f"(cite the authoritative standard(s)/reference(s) the skill is grounded in)"
            )
        for dep in frontmatter_depends_on(skill_dir):
            if dep == name or dep == skill_dir.name:
                errors.append(f"{rel}/SKILL.md: metadata.depends_on cannot reference itself ({dep!r})")
            elif dep not in known_skill_names:
                errors.append(f"{rel}/SKILL.md: metadata.depends_on references unknown skill {dep!r}")

        content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        if "## Security" not in content:
            errors.append(f"{rel}/SKILL.md: missing ## Security section")
        else:
            for sub in SECURITY_SUBSECTIONS:
                if not re.search(rf"^#{{2,4}}\s+{re.escape(sub)}\b", content, re.M):
                    errors.append(f"{rel}/SKILL.md: Security section missing '### {sub}' subsection")
        if not re.search(r"^## Verification checklist", content, re.M):
            errors.append(f"{rel}/SKILL.md: missing '## Verification checklist' section")
        if not re.search(r"^## Common pitfalls", content, re.M):
            errors.append(f"{rel}/SKILL.md: missing '## Common pitfalls' section")
        if not (skill_dir / "CHANGELOG.md").exists():
            errors.append(f"{rel}: missing CHANGELOG.md")

        eval_path = skill_dir / "evals" / "evals.json"
        if not eval_path.exists():
            errors.append(f"{rel}: missing evals/evals.json")
        else:
            try:
                eval_data = json.loads(eval_path.read_text(encoding="utf-8"))
                cases = eval_data.get("evals", [])
                if len(cases) < 3:
                    errors.append(f"{rel}: only {len(cases)} eval cases (minimum 3)")
                for case in cases:
                    if not case.get("assertions"):
                        errors.append(f"{rel}: eval {case.get('id')} missing assertions")
            except json.JSONDecodeError as exc:
                errors.append(f"{rel}/evals/evals.json: invalid JSON: {exc}")

        script_dir = skill_dir / "scripts"
        scripts = sorted(script_dir.glob("*.py")) if script_dir.is_dir() else []
        allowed_tools = frontmatter_allowed_tools(skill_dir)
        declared_tier = frontmatter_security_tier(skill_dir)
        if not allowed_tools:
            errors.append(f"{rel}/SKILL.md: missing or empty allowed-tools")
        if scripts and "Bash" not in allowed_tools:
            errors.append(
                f"{rel}/SKILL.md: skill ships {len(scripts)} script(s) under scripts/ "
                f"but allowed-tools ({allowed_tools}) does not include 'Bash'"
            )
        if declared_tier:
            want_tier = expected_security_tier(allowed_tools)
            if declared_tier != want_tier:
                errors.append(
                    f"{rel}/SKILL.md: security_tier={declared_tier!r} does not match "
                    f"allowed-tools={allowed_tools} (expected {want_tier!r})"
                )
        for script in scripts:
            text = script.read_text(encoding="utf-8")
            script_rel = script.relative_to(root).as_posix()
            if "argparse" not in text:
                errors.append(f"{script_rel}: missing argparse")
            if "--json" not in text:
                errors.append(f"{script_rel}: missing --json support")
            if "if __name__" not in text:
                warnings.append(f"{script_rel}: no explicit __main__ guard found")

    if skill_name and not selected:
        errors.append(f"Unknown skill: {skill_name}")

    metrics = collect_metrics(root, include_tests=False)
    return {"ok": not errors, "errors": errors, "warnings": warnings, "summary": metrics}


_INSTALL_IGNORE = shutil.ignore_patterns(
    "__pycache__", "*.pyc", "*.pyo", ".DS_Store", "Thumbs.db", "scratch",
)


def run_skill_script(
    root: Path,
    skill_name: str,
    script_name: str,
    script_args: list[str],
    cwd: Path | None = None,
) -> int:
    record = find_skill(root, skill_name)
    safe_script = script_name if script_name.endswith(".py") else f"{script_name}.py"
    if (
        not script_name
        or "/" in safe_script
        or "\\" in safe_script
        or Path(safe_script).name != safe_script
    ):
        raise ValueError(f"Invalid script name: {script_name!r}")
    scripts_dir = (record.path / "scripts").resolve()
    script_path = (scripts_dir / safe_script).resolve()
    if not script_path.is_relative_to(scripts_dir):
        raise ValueError(f"Script path escapes skill scripts directory: {script_name!r}")
    if not script_path.is_file():
        raise FileNotFoundError(f"Script not found for {skill_name}: {safe_script}")
    return subprocess.call([sys.executable, str(script_path), *script_args], cwd=cwd or Path.cwd())


def default_install_dir(agent: str, scope: str, root: Path) -> Path:
    home = Path.home()
    if scope == "user":
        mapping = {
            "codex": home / ".agents" / "skills",
            "claude": home / ".claude" / "skills",
            "antigravity": home / ".agents" / "skills",
            # Gemini CLI was retired 2026-06-18 and replaced by Antigravity (agy),
            # which uses the .agents/ convention; keep "gemini" as a legacy alias.
            "gemini": home / ".agents" / "skills",
            "copilot": home / ".copilot" / "skills",
            "cursor": home / ".cursor" / "skills",
            "amp": home / ".config" / "agents" / "skills",
            "opencode": home / ".config" / "opencode" / "skills",
            "grok": home / ".grok" / "skills",
        }
    else:
        mapping = {
            "codex": root / ".agents" / "skills",
            "claude": root / ".claude" / "skills",
            "antigravity": root / ".agents" / "skills",
            "gemini": root / ".agents" / "skills",
            "copilot": root / ".github" / "skills",
            "cursor": root / ".cursor" / "skills",
            "amp": root / ".agents" / "skills",
            "opencode": root / ".opencode" / "skills",
            "grok": root / ".grok" / "skills",
        }
    return mapping[agent]


def resolve_skill_dependencies(
    root: Path, requested: list[SkillRecord],
) -> list[SkillRecord]:
    """Expand requested skills with their transitive ``depends_on`` skills (cycle-safe)."""
    by_name = {r.name: r for r in load_skill_records(root)}
    ordered: list[SkillRecord] = []
    visited: set[str] = set()

    def _visit(record: SkillRecord) -> None:
        if record.name in visited:
            return
        visited.add(record.name)
        for dep_name in record.depends_on:
            if dep_name not in by_name:
                raise KeyError(f"Unknown skill dependency {dep_name!r} required by {record.name!r}")
            _visit(by_name[dep_name])
        ordered.append(record)

    for rec in requested:
        _visit(rec)
    return ordered


def install_skills(
    root: Path,
    agent: str,
    scope: str,
    skill_name: str | None,
    install_all: bool,
    dest: Path | None,
    force: bool,
    bundle_skills: list[str] | None = None,
    project_root: Path | None = None,
) -> list[Path]:
    selected_modes = sum([bool(install_all), bool(skill_name), bool(bundle_skills)])
    if selected_modes == 0:
        raise ValueError("Pass --skill NAME, --bundle NAME, or --all")
    if selected_modes > 1:
        raise ValueError("Pass only one of --skill, --bundle, or --all")
    target_base = project_root if project_root is not None else root
    target_root = (dest or default_install_dir(agent, scope, target_base)).expanduser().resolve()
    if install_all:
        requested = load_skill_records(root)
    elif bundle_skills:
        requested = [find_skill(root, n) for n in bundle_skills]
    else:
        requested = [find_skill(root, skill_name or "")]
    explicit_names = {r.name for r in requested}
    records = resolve_skill_dependencies(root, requested)
    # Check everything first, so a conflict does not leave a half-finished install
    for record in records:
        if not MAX_INSTALL_SKILL_NAME.match(record.name):
            raise ValueError(f"Unsafe skill name: {record.name}")
        target = target_root / record.name
        source = record.path.resolve()
        if source == target.resolve() or source in target.resolve().parents or target.resolve() in source.parents:
            # --force would delete the source before copying it
            raise ValueError(f"Destination overlaps the skill source: {target}")
        if target.exists() and not force and record.name in explicit_names:
            raise FileExistsError(f"Destination already exists: {target}")

    installed: list[Path] = []
    target_root.mkdir(parents=True, exist_ok=True)
    for record in records:
        target = target_root / record.name
        if target.exists():
            if not force:
                continue
            shutil.rmtree(target)
        shutil.copytree(record.path, target, ignore=_INSTALL_IGNORE)
        installed.append(target)
    return installed
