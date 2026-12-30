# Contributing to Materials Simulation Skills

This repository provides validated **Agent Skills** for computational materials science and numerical simulation workflows. Each skill is a self-contained folder (`SKILL.md`, tested Python CLI scripts, domain references, and deterministic evals) that agents load on demand.

Browse existing skills in [docs/SKILLS.md](docs/SKILLS.md) and open directions in [ROADMAP.md](ROADMAP.md). All contributors are expected to follow the [Contributor Covenant Code of Conduct](https://www.contributor-covenant.org/version/2/1/code_of_conduct/).

## What We Accept

The project's value is that its skills are **validated, not just curated** (see [docs/PROTOCOL.md](docs/PROTOCOL.md)). Passing unit tests is necessary, not sufficient: tests confirm code matches what you wrote, not that the science, schema, or cluster directives work in practice.

1. **Verifiable correctness:** Outputs must either reduce to checkable ground truth (closed-form math, manufactured solutions, published benchmarks, named standards) or be reviewed by a domain practitioner. For judgment-heavy domains (such as DFT cutoffs/k-meshes or force-field selection), open a [skill proposal](.github/ISSUE_TEMPLATE/skill_proposal.md) first.
2. **Substantive depth over thin wrappers:** A new top-level skill must solve a meaningful workflow problem comparable to existing skills in its category (for example, `slurm-job-script-generator` or `convergence-study`). We will not accept a standalone skill for a minimal header stub that omits core resources (such as memory or exclusive host control) or for a single trivial formula an agent already computes reliably without a tool. When a change is narrow, extend an existing skill instead.
3. **Independent verification by domain:**
   - **Numerical, V&V, and UQ skills:** Include independent checks (quadrature, finite-difference or solver convergence checks, or published literature benchmarks such as Ishigami / Sobol G-function) over realistic parameter domains.
   - **HPC and scheduler skills:** Cover the real resource model (CPU layout, memory with explicit unit handling, exclusive node/host allocation, accounting, logs/launch context) and real cluster pitfalls. Live scheduler verification (e.g., `sbatch --test-only`, `qstat -f`, `bjobs -l`) is strongly preferred; unverified header stubs will not close scheduler issues.
   - **Data and FAIR schema skills:** Match the actual published schemas (paths, required metadata, and physical units such as SI meters in NOMAD) and validate/read back real external fixtures rather than only custom wrapper blobs.
4. **Honest issue linking:** Use `Part of #<issue>` for incremental steps. Use `Closes #<issue>` only when the full scope of the issue is delivered.
5. **AI-assisted contributions:** AI tools are fine as drafting aids, but you are fully responsible for understanding, testing, and defending every line you submit. Disclose AI use in the PR template, verify the science and edge cases yourself, and keep to **one open feature PR at a time** while review is in progress. Rapid-fire, unverified AI PRs may be closed without merge.

## Quick Start

```bash
git clone https://github.com/HeshamFS/materials-simulation-skills.git
cd materials-simulation-skills
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

Create a branch using a clear prefix (`skill/<name>`, `fix/<desc>`, `docs/<desc>`, `test/<desc>`, `infra/<desc>`), and run the full check suite before opening a PR:

```bash
python -m pytest tests/ -v --tb=short
python -m materials_simulation_skills.cli validate
python -m materials_simulation_skills.cli eval
python tools/build_index.py --check
ruff check materials_simulation_skills tools skills tests
python -m compileall -q skills materials_simulation_skills tools
```

## Adding or Updating a Skill

### 1. Layout and Protocol

Every skill lives under `skills/<category>/<skill-name>/` (see categories in [docs/SKILLS.md](docs/SKILLS.md)):

```text
skills/<category>/<skill-name>/
    SKILL.md
    CHANGELOG.md
    scripts/<tool>.py
    references/<domain_guide>.md
    evals/evals.json
```

Follow [docs/PROTOCOL.md](docs/PROTOCOL.md) as the single source of truth for `SKILL.md` rules:
- Frontmatter: `name` (matches directory, lowercase `a-z`, `0-9`, `-`, max 64 chars), third-person `description` (what it does and when to use it), `allowed-tools`, and `metadata` (`version`, `security_tier`, `standards` citing primary authoritative sources).
- Body under 500 lines (move deep tables and derivations into `references/`).
- Include `## Security` with all four required subsections (`Input Validation`, `File Access`, `Tool Restrictions`, `Safety Measures`), documenting only what the code actually enforces.

### 2. Script Conventions

Scripts must use Python 3.10+ (standard library or NumPy only unless justified) with a pure importable core separate from the CLI:

```python
#!/usr/bin/env python3
"""Short description of what the script computes."""
import argparse
import json
import math
import sys


def compute(value: float) -> dict:
    if isinstance(value, bool) or not math.isfinite(value) or value <= 0:
        raise ValueError("value must be a positive finite number")
    return {"metric": value}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--value", type=float, required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        results = compute(args.value)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    payload = {"inputs": {"value": args.value}, "results": results, "notes": []}
    if args.json:
        print(json.dumps(payload, indent=2, allow_nan=False))
    else:
        print(f"metric: {results['metric']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

Key rules:
- `--json` emits `{"inputs": {...}, "results": {...}, "notes": [...]}` with `allow_nan=False`.
- Exit code `2` with a clear `stderr` message on invalid input; exit code `1` on runtime errors; `0` on success.
- Reject `NaN`, `Inf`, `bool` (where numeric is expected), control characters, and malformed inputs.
- Scripts that read files must check `path.is_dir()` and enforce `path.stat().st_size` limits before reading into memory.
- No `eval`, `exec`, `pickle`, `shell=True`, or hidden network calls.

### 3. Tests and Deterministic Evals

Every script needs three layers of tests:
1. **Unit tests** in `tests/unit/test_<script>.py` testing the pure function directly (exact/analytical values, edge cases, invalid inputs). Load skill scripts with `tests.unit._utils.load_module`.
2. **CLI integration tests** in `tests/integration/test_<script>_cli.py` testing `--json` output, text output, and exit code `2` on invalid input.
3. **Deterministic `script_checks`** in `skills/<category>/<skill>/evals/evals.json` (at least 3 cases, verified by `mss eval`; see [docs/EVAL_HARNESS.md](docs/EVAL_HARNESS.md)).

### 4. Registering a New Skill

When adding a new skill directory (not needed when editing an existing skill):
1. Add the skill card to `README.md` and its entry to `docs/SKILLS.md`.
2. Update the skill count in `docs/SECURITY.md`.
3. Add a one-line blurb in `site/config.json` (and update `planned` if applicable) and verify `python -m pytest tests/unit/test_build_site.py`.
4. Regenerate `skills_index.json` and `.claude-plugin/marketplace.json` with `python tools/build_index.py`.

Do not edit global release counts in `docs/EVALUATION_METHODOLOGY.md` in feature PRs; those are updated at release time.

## Pull Request Process

- Fill out every section of [.github/PULL_REQUEST_TEMPLATE.md](.github/PULL_REQUEST_TEMPLATE.md), including independent verification and AI disclosure.
- Keep each PR focused on one issue or skill.
- Use `Part of #<issue>` unless the full scope of the issue is complete.
- Wait for review on an open feature PR before opening another.

## Getting Help

Open a [GitHub Issue](https://github.com/HeshamFS/materials-simulation-skills/issues) (use `bug` for defects, `skill-proposal` for new skills, or `documentation` for docs).
