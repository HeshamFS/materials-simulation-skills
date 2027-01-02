# Changelog

## Unreleased

### Fixed
- `scripts/fair_roundtrip.py`: a malformed row in a Materials Project
  `structure.lattice.matrix` and a non-object `system` entry in a NOMAD document are
  reported as validation errors (exit 2) instead of crashing with `TypeError` /
  `AttributeError` (exit 1). The lattice parameters are computed once per document.
- `scripts/fair_roundtrip.py`: `--manifest` and `--structure` files are checked
  against the size limits from the filesystem before they are read, so an oversized
  or directory path is refused without loading it into memory.
- `scripts/fair_roundtrip.py`: a validation failure now always writes the `Error:`
  line to stderr, including with `--json`, as `docs/PROTOCOL.md` asks.

### Added
- `scripts/fair_roundtrip.py`: `--json` output carries `notes`, and every JSON
  document is dumped with `allow_nan=False`.
- `references/schema_roundtrip.md`: VASP `Cartesian`/`Kartesian` coordinate mode
  named correctly.

## 1.3.0 - 2026-12-25

### Added
- `scripts/fair_roundtrip.py`: exports a fair manifest + VASP 5 POSCAR to OPTIMADE
  v1.2 (`structure` JSON:API entry), NOMAD archive-style, and Materials Project
  document shapes; validates each document against its published schema fields;
  imports each document back into a bare manifest and reports lossless round-trip
  (`results.roundtrip.lossless` / `mismatches`). Supports `--read-back` to validate
  and restore a saved export, `--out` for standalone documents, and exit code 2 on
  malformed manifests, POSCARs, or schema violations.
- `evals/evals.json`: new deterministic case `schema_roundtrip_optimade_nomad_mp`
  with three `script_checks` (one per target) pinned to
  `evals/files/fair_manifest.json` and `evals/files/POSCAR`.
- `references/schema_roundtrip.md`: field mappings, extension namespaces
  (`_mss_fair_manifest`, `mss_fair`, `fair_manifest`), validation rules, and limits.
- Tests: `tests/unit/test_fair_roundtrip.py` and
  `tests/integration/test_cli_fair_roundtrip.py`.

## 1.2.3 - 2026-12-22

### Fixed
- `--units` accepts expressions such as `m^2/s`, `W/(m*K)`, `J m^-3` and `°C`.
- `--engine-version` is checked for control characters like the other text fields.

## 1.2.2 - 2026-06-24

- Docs: added a "Verification checklist" section (7 evidence-based items tied to
  `fair_checks.has_hashes_for_existing_files`, `missing_files`, per-file `sha256`,
  `engine_version`, `units`, `structure_id`, and `--out` output) and a
  "Common pitfalls & rationalizations" table (6 rows) so agents validate the
  manifest's real output instead of trusting a clean exit code.

## 1.2.0 - 2026-06-23

- Evals: made all three eval cases discriminating by adding `script_checks` that pin
  `fair_packager.py --json` output to verified values — per-file `sha256` and
  `size_bytes`, the parsed `units`, `structure_id`, `engine_version`, `missing_files`
  ordering, the `manifest_schema`, and the tri-state `has_hashes_for_existing_files`
  (`true` with files, `null` with none). A from-memory agent cannot reproduce these
  exact hashes, so the cases now measure the skill's real output rather than generic
  domain knowledge.
- Fixtures: added committed `evals/files/` inputs (`in.lammps`, `data.lmp`,
  `log.lammps`, `POSCAR`, `OUTCAR`) so the hash checks are reproducible.

## 1.1.0 - 2026-06-23

- Docs: rewrote the "Script Outputs" section to show the real `--json` envelope
  (`inputs` + `results.manifest.<field>`) instead of a misleading flat list, and noted
  that `--out` writes only the bare manifest object (F3).
- Script: `fair_checks.has_hashes_for_existing_files` is now tri-state — it emits `null`
  when there are no existing files (check not applicable) instead of a vacuously `true`
  value (F4).
- Security/hardening: added an entry-count cap (max 1000 input/output/unit entries) and a
  per-field length cap (max 4096 characters); both raise exit code 2. Documented these
  alongside the existing control-character and 500 MB file-size limits.
- Docs: corrected the "Error Handling" and "Security" wording to describe the tool's
  actual path handling — arbitrary and absolute paths are inventoried by design, and
  `--out` is not sandboxed to the working directory (F1, F2).
- Tests: added `tests/unit/test_fair_packager.py` with regression coverage for the
  tri-state FAIR check and the new input caps.

## 1.0.0 - 2026-05-18

- Initial FAIR simulation packaging skill.
