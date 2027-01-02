---
name: fair-simulation-packager
description: >
  Create FAIR-minded reproducibility bundles for materials simulations by
  collecting input/output file inventories, hashes, units, engine versions,
  structure identifiers, provenance, and NOMAD/OPTIMADE/Materials Project
  friendly metadata. Use before publishing, sharing, archiving, or handing
  simulation results to another agent.
allowed-tools: Read, Bash, Write, Grep, Glob
metadata:
  last_deterministic_eval: "2026-12-25"
  agent_evaluation_status: "not_revalidated"
  author: HeshamFS
  version: "1.3.0"
  security_tier: high
  security_reviewed: true
  tested_with:
    - claude-code
  last_evaluated: "2026-06-23"
  eval_cases: 4
  last_reviewed: "2026-06-24"
  standards:
    - "FAIR Guiding Principles (Wilkinson et al. 2016, Sci. Data)"
    - "OPTIMADE API v1.2 structure property schemas (schemas.optimade.org)"
    - "NOMAD archive / Metainfo entry metadata conventions"
    - "Materials Project API document schema (mp-api MPDataDoc)"
    - "FIPS 180-4 Secure Hash Standard (SHA-256)"
---

# FAIR Simulation Packager

## Goal

Build a minimal reproducibility manifest for materials simulation results so another person or agent can understand what was run, with which inputs, and how outputs should be interpreted.

## Requirements

- Python 3.10+
- No external dependencies
- Works on Linux, macOS, and Windows

## Inputs to Gather

| Input | Description | Example |
|-------|-------------|---------|
| Project name | Human-readable bundle name | `al-cu-diffusion-study` |
| Engine | Simulation code | `LAMMPS`, `VASP`, `MOOSE` |
| Input files | Files needed to rerun | `in.lammps,data.lmp` |
| Output files | Files needed to verify results | `log.lammps,traj.dump` |
| Structure ID | Database or local identifier | `mp-149` |
| Units | Field/unit mapping | `energy=eV,length=angstrom` |

## Decision Guidance

- Always include input files, output files, code version, and units.
- Include hashes for every file that exists locally.
- Include structure identifiers when using Materials Project, NOMAD, OPTIMADE, CIF, POSCAR, or internal database records.
- Record missing files as warnings instead of silently dropping them.

## Script Outputs

`scripts/fair_packager.py --json` prints an envelope with two top-level keys:

- `inputs`: the parsed CLI arguments echoed back (note: `inputs.inputs` is the raw
  comma-separated string passed via `--inputs`, not the per-file records).
- `results`: contains a single key `manifest`.

`results.manifest` contains these fields:

- `project_name`, `engine`, `engine_version`, `structure_id`, `units`
- `file_inventory` with `inputs` and `outputs`, each a list of per-file records
  (`path`, `exists`, and when the file exists, `size_bytes` and `sha256`)
- `missing_files`: paths that do not exist on disk
- `provenance` (`working_directory`, `manifest_schema`)
- `fair_checks`: `has_inputs`, `has_outputs`, `has_units`, `has_engine_version`, and
  `has_hashes_for_existing_files` (`true`/`false`, or `null` when no files exist so the
  check is not applicable)
- `recommended_next_steps`

Parse fields at `results.manifest.<field>`. When `--out PATH` is given, only the bare
`manifest` object (not the `inputs`/`results` envelope) is written to `PATH`.

`scripts/fair_roundtrip.py --json` prints the same
`{"inputs": {...}, "results": {...}, "notes": [...]}` envelope for schema
round-tripping (`--target optimade|nomad|materials-project`). `notes` says what the
results do not state in a field: whether the round-trip was lossless, and that
read-back restored the manifest. A validation failure exits 2 with an `Error:` line
on stderr, and the `{"error": ...}` object on stdout when `--json` was given.
Export mode (`--manifest PATH --structure POSCAR`) returns:

- `results.target`: the target schema name.
- `results.exported`: the schema document (OPTIMADE JSON:API `data` entry, NOMAD
  archive-style entry, or Materials Project document).
- `results.schema_checks`: `{"valid": true, "errors": []}` after schema validation.
- `results.roundtrip`: `{"lossless": bool, "mismatches": [dotted paths],
  "restored_manifest": {...}}`.

Read-back mode (`--read-back PATH`) returns `results.schema_checks` and
`results.restored_manifest` (no export). See `references/schema_roundtrip.md` for the
field mappings and the `_mss_fair_manifest` / `mss_fair` / `fair_manifest` extension
blocks. When `--out PATH` is given in export mode, only the bare exported document is
written to `PATH`.

## Workflow

```bash
python3 skills/data-management/fair-simulation-packager/scripts/fair_packager.py \
  --project-name al-cu-diffusion \
  --engine LAMMPS \
  --inputs in.lammps,data.lmp \
  --outputs log.lammps,traj.dump \
  --units energy=eV,length=angstrom,time=ps \
  --structure-id local:alcu-cell-001 \
  --json
```

Use `--out manifest.json` only when the user wants a manifest file written.

To export the manifest to a repository schema and verify the read-back:

```bash
python3 skills/data-management/fair-simulation-packager/scripts/fair_roundtrip.py \
  --manifest manifest.json \
  --structure POSCAR \
  --target optimade \
  --json
```

Use `--out exported.json` to save the bare schema document, or `--read-back exported.json
--target optimade --json` to validate an existing export and restore the manifest.

## Error Handling

Missing files are reported in `missing_files` (exit code 0). Invalid input stops with
exit code 2: malformed unit entries, fields containing control characters, fields longer
than 4096 characters, more than 1000 input or output entries, or a file larger than
500 MB. Note that ordinary file paths — including absolute paths and paths containing
`..` — are accepted and inventoried; the tool reads file contents only to compute
metadata and SHA-256 hashes.

`fair_roundtrip.py` exits 2 on invalid manifests, malformed POSCARs (VASP 4 files
without a species-names line, non-element species labels, non-finite coordinates or
scale, zero-volume cells, truncated lines), schema-validation failures, missing
`--structure`, unreadable or oversized JSON files, and non-finite JSON constants
(`NaN`/`Infinity`). `--read-back` combined with `--out` or `--structure` is rejected
with exit 2; `--out` write failures exit 1. No network calls are made.

## Limitations

This skill creates a metadata manifest and local schema documents. It does not upload
to NOMAD, Materials Project, or an OPTIMADE provider. `fair_roundtrip.py` treats the
POSCAR as a fully occupied 3D-periodic structure (molecular or disordered structures
are out of scope) and exports the documented schema subsets in
`references/schema_roundtrip.md`.

## Verification checklist

- [ ] Confirmed `fair_checks.has_hashes_for_existing_files` is `true` (not `null` or `false`); a `null` means no listed file existed on disk, so re-run from the directory where the files actually live before trusting the manifest.
- [ ] Reviewed `missing_files` and confirmed it is empty, or recorded an explicit reason for each entry — every missing path means an input/output was named but not hashed, so the bundle is not reproducible as-is.
- [ ] Spot-checked at least one `sha256` in `results.manifest.file_inventory` against an independent `sha256sum`/`Get-FileHash` of the same file to confirm the recorded digest matches the bytes on disk.
- [ ] Confirmed `engine_version` is a real version string and not the default `"unknown"`; pass `--engine-version` so the bundle records the exact code build.
- [ ] Verified `units` is non-empty and every reported quantity (energy, length, time, etc.) has an entry, so downstream consumers do not have to guess the unit system.
- [ ] Confirmed `structure_id` is populated when a Materials Project / NOMAD / OPTIMADE / CIF / POSCAR structure was used, so the structure identity is recoverable.
- [ ] When `--out PATH` was used, opened `PATH` and confirmed it holds the bare `manifest` object (not the `inputs`/`results` envelope) and that no unintended path outside the working directory was written.
- [ ] After a schema export, confirmed `results.schema_checks.valid` is `true` and `results.roundtrip.lossless` is `true` with `mismatches: []`; a `false` value means a manifest field was dropped or altered in the export.
- [ ] Confirmed the `--structure` POSCAR has a VASP 5 species-names line with element symbols; the exporter never infers element identity from a species-less file.
- [ ] When `--out exported.json` saved an export, re-ran with `--read-back exported.json --target <same target>` and confirmed the restored manifest matches the original.

## Common pitfalls & rationalizations

| Tempting shortcut | Why it's wrong / what to do |
|-------------------|-----------------------------|
| "It exited 0, so the bundle is complete." | Exit 0 only means no validation error; missing files are reported in `missing_files` with exit 0. Inspect `missing_files` and `fair_checks` before trusting completeness. |
| "`has_hashes_for_existing_files` is `null`, close enough to `true`." | `null` means *no listed file existed on disk* — nothing was hashed. Re-run from the correct directory so the files are found and actually digested. |
| "Skip `--engine-version`, the engine name is enough." | The script defaults `engine_version` to `"unknown"`, which silently breaks reproducibility. Always pass the concrete build/version. |
| "Parsing `inputs.inputs` from the JSON gives me the per-file records." | `inputs.inputs` is the raw comma-separated CLI string echoed back, not the records. Read per-file data from `results.manifest.file_inventory.inputs/outputs`. |
| "The manifest captures the structure, so the run is fully reproducible." | This skill only inventories files, hashes, units, and IDs. It does not record code commit, container digest, or parser versions — follow `recommended_next_steps` and add those yourself. |
| "Absolute paths or `..` will be rejected, so the inventory is sandboxed." | Paths are not sandboxed — absolute and `..` paths are inventoried as given, and `--out` can write outside the working directory. Verify the paths you pass are the intended ones. |
| "`roundtrip.lossless: false` is fine if only provenance changed." | Any entry in `roundtrip.mismatches` means the read-back manifest differs from the input. Treat it as a failed export and fix the mapping before trusting the document. |
| "`--target optimade` uploaded the entry to an OPTIMADE provider." | All three targets produce local JSON documents validated against schema field rules; no network calls or uploads happen. |
| "The export is a full upstream NOMAD/Materials Project document." | Each export is the documented subset in `references/schema_roundtrip.md`; manifest fields without a native slot live only in the extension block (`_mss_fair_manifest`, `mss_fair`, or `fair_manifest`). |

## Security

### Input Validation

- `--project-name` and `--engine` are required and must be non-empty after stripping
  whitespace; an empty value stops with exit code 2.
- `--project-name`, `--engine`, `--structure-id` (when given), and every file path are
  checked for control characters (`ord < 32`) and a 4096-character maximum length; either
  condition stops with exit code 2.
- `--inputs` and `--outputs` are split on commas and capped at 1000 entries each; more
  entries stop with exit code 2.
- `--units` entries must be `key=value`; both the key and the value must match the
  allowlist `^[A-Za-z0-9_.:/@+-]+$`. A missing `=` or a non-matching key/value stops with
  exit code 2.
- There are no numeric inputs, so no finite/positive numeric checks are performed.
- `fair_roundtrip.py` validates the manifest against the v1 schema (required/known
  fields, 64-character lowercase SHA-256 digests, non-negative `size_bytes`, control
  characters, 4096-character field cap, 1000 inventory entries per role) and the POSCAR
  (VASP 5 species-names line of element symbols `^[A-Z][a-z]?$`, integer counts with a
  positive total capped at 100000 sites, 3 finite non-singular lattice vectors, finite
  coordinates). Every violation stops with exit code 2.
- `fair_roundtrip.py` rejects non-finite JSON constants (`NaN`/`Infinity`) when parsing
  manifests or exported documents, caps JSON inputs at 5 MB and POSCAR input at 4 MB,
  and validates the exported document against the target schema before accepting it.

### File Access

- The script reads each existing input/output file in 1 MB chunks to compute its
  `size_bytes` and SHA-256 hash; files that do not exist are recorded but not read.
- A file larger than 500 MB stops with exit code 2 before it is hashed.
- The script writes no files unless `--out PATH` is given, in which case it writes exactly
  one file (the bare manifest JSON) to that path; otherwise all output goes to stdout.
- `fair_roundtrip.py` reads only the file passed to `--manifest` or `--read-back` (at most 5 MB),
  the POSCAR passed to `--structure` (at most 4 MB), and writes only the bare exported document
  passed to `--out`; it makes no network requests and writes no other files.
- Paths are not sandboxed: absolute paths and paths containing `..` are accepted for both
  the inventoried files and `--out`. If `--out` points outside the working directory, the
  file is written there as requested.

### Tool Restrictions

- `Bash` is used to run the bundled `scripts/fair_packager.py` and
  `scripts/fair_roundtrip.py`; both use only the Python standard library.
- `Read`, `Write`, `Grep`, and `Glob` are declared so the skill can inspect the working
  directory and read or write manifest/metadata files when guiding the user; they are not
  invoked by the scripts themselves, which perform all of their own file I/O directly.

### Safety Measures

- No `eval`, `exec`, `os.system`, or `subprocess` calls; the scripts do not shell out and
  parse arguments with `argparse`.
- Output is emitted as JSON via `json.dumps` (or a short plain-text summary without
  `--json`).
- DoS caps bound resource use: 500 MB per inventoried file, 1000 entries per
  input/output list, 4096 characters per field, 100000 POSCAR sites, 5 MB JSON inputs,
  and 4 MB POSCAR inputs.

## References

- See `references/fair_manifest.md` for recommended manifest fields.
- See `references/schema_roundtrip.md` for the OPTIMADE / NOMAD / Materials Project
  field mappings, validation rules, extension namespaces, and limits.
- OPTIMADE v1.2 structure property schemas:
  https://schemas.optimade.org/defs/v1.2/properties/optimade/structures/

## Version History

- 1.3.0: Added `scripts/fair_roundtrip.py` for lossless OPTIMADE/NOMAD/Materials
  Project export, schema validation, and read-back; added the
  `schema_roundtrip_optimade_nomad_mp` deterministic eval case,
  `references/schema_roundtrip.md`, committed `evals/files/fair_manifest.json`, and
  unit/integration tests.
- 1.2.3: Accept compound unit expressions.
- 1.2.0: Made eval cases discriminating by pinning the script's exact `--json`
  output (per-file `sha256`/`size_bytes`, `units`, `structure_id`, `engine_version`,
  `missing_files`, and the tri-state `has_hashes_for_existing_files`) against
  committed `evals/files/` fixtures.
- 1.1.0: Documented the real `--json` envelope shape; made
  `has_hashes_for_existing_files` tri-state (`null` when no files exist); added entry-count
  (1000) and field-length (4096) caps; corrected the Error Handling and Security wording
  to describe actual path behavior.
- 1.0.0: Initial FAIR simulation packaging skill.
