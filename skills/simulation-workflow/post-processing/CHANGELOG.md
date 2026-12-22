# Changelog

All notable changes to this skill will be documented in this file.

## [1.1.6] - 2026-12-22

### Fixed
- `comparison_tool.py`: an unknown `--field` is an error instead of comparing another column; the nested `fields` layout is read; the reference is sorted before interpolation; points outside its range are left out with a warning; `interpolated` is true only if it happened; new `warnings` field.
- `report_generator.py`: a residual is converged when it is at or below `--residual-tolerance` (new, default 1e-6). A flat residual above it is `stalled`; before it was called converged.
- `report_generator.py`: NaN, Inf or missing values fail the finite-value check; `field_10` sorts after `field_9`.
- `derived_quantities.py`: missing samples are rejected instead of dropped; interfaces exactly on the threshold are counted; 2D `total_variation` is weighted by the grid spacing (unchanged for spacing 1); unsupported dimensions exit 2.
- `profile_extractor.py`: distances are physical when the domain size or spacing is known; points outside the domain are rejected; the nearest slice is used; interfaces exactly on the threshold are found.
- `statistical_analyzer.py`: `and` binds tighter than `or` in `--region`; a missing axis is an error; one outlier is not a second mode; fractional percentiles keep their name.
- `time_series_analyzer.py`: a constant series is "constant", a growing one "diverging"; the rate is null where time does not advance.
- All scripts exit 2 (not 1) for bad input, as documented.

## [1.1.5] - 2026-12-22

### Fixed
- `time_series_analyzer.py`: a missing residual or a quoted CSV column could shift
  samples and report false convergence. Incomplete, non-numeric or non-finite
  samples, and a time axis of a different length, are now rejected
  (contributed by @Ychris12138 in #20).
- `comparison_tool.py`, `field_extractor.py`: read CSV with Python's `csv` module,
  so quoted commas no longer shift columns and missing cells keep their row.
  `comparison_tool.py` rejects missing or non-finite samples instead of pairing
  the wrong points.
- `report_generator.py`: a history with a missing or non-finite value in its last
  10 samples (e.g. a run that diverged to NaN) is no longer reported as converged.
  `invalid_samples` gives the number of ignored samples.
- All CSV readers accept padded headers and a space before a quoted cell, and
  reject rows with more cells than the header.

### Changed
- `time_series_analyzer.py` exits with code 2 (previously 1) for invalid input
  such as malformed JSON or an unsupported format. With `--json` it also prints
  an `error` object.
- Quantities logged only every few steps, with `null` in between, must be filtered
  together with their time axis before analysis.

## [1.1.4] - 2026-10-19

### Added
- 2 defect-focused skill eval scenarios with portable analytic or rejection checks.

### Fixed
- Use consistent nodal/cell quadrature, Euclidean contour lengths, standardized moments, and finite-input checks.

## [1.1.3] - 2026-06-24

### Added
- **"Verification checklist" section** in SKILL.md (7 evidence-based items) tying
  trust in a result to concrete artifacts the scripts actually emit: listing real
  field names/shape via `field_extractor.py --list`, choosing the right
  convergence test (`--absolute-threshold`/`convergence_threshold` for residuals
  vs `--detect-steady-state`/`steady_state` for physical quantities), reconciling
  `convergence.type`/`rate` with `steady_state.reached`, conservation drift via
  `derived_quantities.py --quantity mass`/`integral`, the echoed `spacing` block
  and absence of the inconsistent-`dx` warning, non-finite (NaN/Inf) guards, and
  mapping `comparison_tool.py` error to the documented agreement bands.
- **"Common pitfalls & rationalizations" table** (7 rows) covering domain-specific
  rationalizations: misreading `steady_state.reached`, mistaking a stalled
  plateau for convergence, assuming field names/grid size, treating two-grid
  agreement as mesh independence, conflating volume fraction with conserved mass,
  the `dx=1.0` grid-unit fallback, and "it ran so it's valid".

### Changed
- Bumped SKILL.md `version` to 1.1.3 and added the matching Version History entry.
  Documentation only; no script behavior change.

## [1.1.1] - 2026-06-23

### Fixed
- **`statistical_analyzer.py` `--region` now actually filters** (was a stub that
  silently returned whole-field statistics under a region label). Coordinates
  are derived from the field shape and grid spacing (explicit `dx`/`dy` or
  `Lx`/`Ly` via `dx = Lx/(nx-1)`); the parsed condition is applied as a real
  per-cell coordinate mask. SKILL.md and the Security section were corrected to
  match (only `x`/`y`/`z` vs numbers, joined by `and`/`or`; invalid input exits 2).
- **`report_generator.py` reads the nested `fields.*.values` layout.** The
  statistics section previously found only top-level flat fields and reported an
  empty final-state for the skill's own nested fixture format; it now discovers
  fields from both the top level and `fields`, skipping scalar metadata
  (`timestep`, `time`, `dx`, ...).
- **`derived_quantities.py` grid spacing gives explicit `dx`/`dy`/`dz`
  precedence.** Explicit spacing was being unconditionally overwritten by the
  node-based `Lx/(nx-1)` formula whenever a domain size was present (≈11% error
  on a cell-centered 10-cell field). A warning is emitted on genuinely
  inconsistent input.

### Added
- `time_series_analyzer.py --absolute-threshold` convergence mode: the
  physically correct `|x_final| <= tol` test for residual/error quantities,
  alongside the relative steady-state test for physical quantities.
- Residual-vs-physical interpretation guidance in SKILL.md and
  `statistical_methods.md`, reconciling the steady-state and convergence signals.
- `--bins` (statistical_analyzer) and `--window` (time_series_analyzer) bounds
  validation (positive, with an upper cap; exit 2 on bad input).
- Regression unit tests for each of the above fixes.

### Changed
- Corrected the SKILL.md Output Format example, `data_formats.md` output-schema
  section, and Version History to reflect what scripts actually emit (no
  fabricated `script`/`version`/`input_file` keys; documented the
  `derived_quantities.py` `{inputs, results}` envelope).
- Fixed eval case 2 assertions to interpret residual convergence correctly.

## [1.1.0] - 2026-03-26

### Added
- Optimized description for agent discovery (agentskills.io compliant)
- Evaluation suite with test cases and assertions
- Security review documentation with risk tier classification
- Standardized metadata block (author, version, security_tier, tested_with)
- This CHANGELOG file

### Changed
- Updated SKILL.md frontmatter with metadata block

## [1.0.0] - 2026-02-25

### Added
- Initial release
- Field extraction, time-series analysis, line profiles, statistical summaries, derived quantities, comparison tools, report generation
- CLI scripts with --json output and argparse interface
- Reference documentation
