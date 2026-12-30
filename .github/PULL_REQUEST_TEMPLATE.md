## Summary and Practical Value

<!-- Briefly describe what this PR changes, what real problem it solves for a computational materials scientist or simulation engineer, and why an agent needs a dedicated script here instead of computing the answer directly. -->

## Type of Change

- [ ] New skill (must match the depth of existing sibling skills; prefer extending an existing skill when scope is small)
- [ ] Enhancement to existing skill
- [ ] Bug fix
- [ ] Documentation
- [ ] Tests
- [ ] CI / infrastructure

## Related Issues

<!-- Use "Part of #123" for incremental work. Use "Closes #123" only when the full scope of the issue is delivered. -->

## Independent Verification (Required)

<!-- Passing your own unit tests only confirms the code matches what you wrote, not that the science, schema, or cluster directives work in practice. Explain how you independently verified correctness:
- Numerical / V&V / UQ: independent quadrature, solver convergence study, or published benchmark reference.
- HPC / Schedulers: live scheduler test (e.g., sbatch --test-only, qstat -f, bjobs -l) or official spec checks covering real cluster pitfalls.
- Data / FAIR schemas: validation and read-back against real external fixtures from OPTIMADE, NOMAD, or Materials Project (not only self-generated wrappers).
- Domain judgment: review by a domain practitioner.
-->

## AI Assistance Disclosure

<!-- If AI tools were used to draft code, docs, or tests, state which tool was used, what you manually verified, what live tools/solvers/schedulers you tested against, and what remains unverified. Contributors remain responsible for every line submitted. -->

## Checklist

### All PRs

- [ ] Full test suite passes locally (`python -m pytest tests/ -v --tb=short`)
- [ ] Skill validation passes (`python -m materials_simulation_skills.cli validate`)
- [ ] Deterministic evals pass (`python -m materials_simulation_skills.cli eval`)
- [ ] Generated index is up to date (`python tools/build_index.py --check`)
- [ ] Lint and compile checks pass (`ruff check materials_simulation_skills tools skills tests` and `python -m compileall -q skills materials_simulation_skills tools`)
- [ ] No new runtime dependencies beyond NumPy (or clearly justified above)
- [ ] Cross-platform safe (Linux, macOS, Windows; forward slashes; UTF-8/LF; ASCII-only new files where practical)
- [ ] No unrelated edits to global counts in release prose docs (e.g., `docs/EVALUATION_METHODOLOGY.md`)

### New or Updated Skill PRs

- [ ] Substantial engineering depth (comparable to existing skills in the same category, not a thin wrapper or trivial formula)
- [ ] Directory layout follows `skills/{category}/{skill-name}/` and `name` matches the directory name
- [ ] `SKILL.md` is under 500 lines and includes `metadata.version`, `metadata.security_tier`, `metadata.standards` (authoritative primary sources), and `CHANGELOG.md`
- [ ] `## Security` has all four required subsections (`Input Validation`, `File Access`, `Tool Restrictions`, `Safety Measures`) matching only what the code actually enforces
- [ ] Scripts expose a pure-function core, `argparse` `--help`, and `--json` emitting `{"inputs": {...}, "results": {...}, "notes": [...]}` with `allow_nan=False`
- [ ] Scripts reject `NaN`, `Inf`, `bool` where numeric, control characters, and malformed inputs with exit code `2` and a clear `stderr` message (exit `1` for runtime errors)
- [ ] File-reading scripts check `is_dir()` and `stat().st_size` limits before reading files into memory
- [ ] Deterministic `script_checks` added in `evals/evals.json` plus unit tests (`tests/unit/`) and CLI integration tests (`tests/integration/`)
- [ ] If adding a new skill: updated `README.md`, `docs/SKILLS.md`, `docs/SECURITY.md`, `site/config.json`, `.claude-plugin/marketplace.json`, and `skills_index.json` (and verified `python -m pytest tests/unit/test_build_site.py`)

### Bug Fix PRs

- [ ] Reproducing test added before fix
- [ ] Fix verified against the reproducing test
