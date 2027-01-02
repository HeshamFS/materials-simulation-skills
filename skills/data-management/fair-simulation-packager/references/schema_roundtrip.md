# Schema round-tripping: OPTIMADE, NOMAD, Materials Project

`scripts/fair_roundtrip.py` exports a `fair_packager.py` manifest (plus a POSCAR
structure) to three published metadata shapes and reads each exported document back
into the original manifest without loss. It is an offline serializer/validator: it
never contacts NOMAD, Materials Project, or an OPTIMADE provider.

## Inputs

- `--manifest PATH`: the bare manifest written by `fair_packager.py --out`, or the
  `{"inputs", "results": {"manifest"}}` envelope printed by `fair_packager.py --json`.
- `--structure PATH`: a VASP 5 `POSCAR`/`CONTCAR` (species-names line required;
  `Direct` or `Cartesian`/`Kartesian` coordinates; optional `Selective dynamics` line;
  positive scale factor or negative target volume). The species line must list
  chemical element symbols (`^[A-Z][a-z]?$`). Only full-occupancy ordered structures
  are represented; partial occupancies are not parsed.
- `--target optimade|nomad|materials-project`: selects the export schema.
- `--read-back PATH`: instead of exporting, validate an exported document and restore
  the manifest (round-trip across two invocations).
- `--out PATH` (export mode only): write the bare exported document (not the
  `inputs`/`results` envelope) to `PATH`.

## Export mappings

Every export embeds a namespaced extension object carrying `schema:
"materials-simulation-skills.fair-roundtrip.v1"` plus the manifest fields that the
target schema has no native slot for. Native fields are mapped first; the extension
only holds the remainder.

### OPTIMADE (`--target optimade`)

Document shape: a JSON:API single-resource response `{"data": {"id", "type":
"structures", "attributes": {...}}}` following the OPTIMADE v1.2 structure property
definitions (`https://schemas.optimade.org/defs/v1.2/properties/optimade/structures/`).

| OPTIMADE property | Source |
|-------------------|--------|
| `data.id` | slug of `structure_id` (else `project_name`) |
| `data.type` | `"structures"` |
| `chemical_formula_descriptive` | full composition formula from `species_at_sites`, e.g. `Al4` or `H2O` |
| `chemical_formula_reduced` | gcd-reduced formula, e.g. `Al` or `HO` |
| `elements` | sorted unique element symbols from `species_at_sites` |
| `nelements` | `len(elements)` |
| `nsites` | number of sites |
| `lattice_vectors` | 3x3 angstrom vectors (rows) after POSCAR scale factor |
| `cartesian_site_positions` | `nsites` angstrom positions |
| `species_at_sites` | element symbol per site, POSCAR order |
| `dimension_types` | `[1, 1, 1]` (POSCAR is 3D-periodic) |
| `nperiodic_dimensions` | `3` |
| `structure_features` | `[]` (ordered, non-disordered sites) |
| `immutable_id` | `manifest.structure_id` (omitted when `null`) |
| `_mss_fair_manifest` | `{schema, project_name, engine, engine_version, units, file_inventory, missing_files, provenance, fair_checks, recommended_next_steps}` |

Validation enforces the required v1.2 properties and their invariants:
`nsites == len(cartesian_site_positions) == len(species_at_sites)`,
`nelements == len(elements)`, sorted unique `elements`, finite 3x3
`lattice_vectors` with non-zero volume, finite Nx3 positions, valid element
symbols, `dimension_types` entries in `{0, 1}` summing to `nperiodic_dimensions`,
known `structure_features` values, and formulas/elements that agree with
`species_at_sites`.

### NOMAD (`--target nomad`)

Document shape: a NOMAD archive-style entry (subset of the NOMAD archive JSON
fields; offline, not a NOMAD upload).

| NOMAD key | Source |
|-----------|--------|
| `entry_id` | slug of `structure_id` (else `project_name`), `^[a-z0-9][a-z0-9_-]{0,63}$` |
| `mainfile` | `<entry_id>.fair-manifest.json` |
| `parser_name` | `"mss-fair-roundtrip"` |
| `program_name` | `manifest.engine` |
| `program_version` | `manifest.engine_version` |
| `material_id` | `manifest.structure_id` (omitted when `null`) |
| `chemical_formula` | `chemical_formula_descriptive` derived from `atom_labels` |
| `system[0].system_name` | `manifest.project_name` |
| `system[0].lattice_vectors` | 3x3 angstrom lattice matrix (rows) |
| `system[0].atom_labels` | element symbol per site |
| `system[0].atom_positions` | `nsites` angstrom positions |
| `mss_fair` | `{schema, units, file_inventory, missing_files, provenance, fair_checks, recommended_next_steps}` |

Validation enforces: valid `entry_id`, exact `parser_name`, non-empty
`program_name`/`program_version`/`mainfile`/`system[0].system_name`, one system
entry, finite non-singular lattice, `len(atom_positions) == len(atom_labels)`,
element-symbol labels, and `chemical_formula` consistent with `atom_labels`.

### Materials Project (`--target materials-project`)

Document shape: an `mp-api`-style document (subset of `MPDataDoc` fields).

| Materials Project key | Source |
|-----------------------|--------|
| `material_id` | `manifest.structure_id`, or `mss-<slug(project_name)>` when `null` |
| `formula_pretty` | gcd-reduced formula from site composition |
| `chemsys` | sorted `elements` joined with `-` |
| `elements` | sorted unique element symbols |
| `nelements` | `len(elements)` |
| `nsites` | number of sites |
| `composition` | element -> integer site count (as float) |
| `composition_reduced` | gcd-reduced counts |
| `structure.lattice` | `a, b, c, alpha, beta, gamma, volume` plus 3x3 `matrix` (angstrom, degrees, angstrom^3) |
| `structure.sites` | per site: `species[{element, occu: 1.0}]`, `abc`, `xyz`, `label` |
| `fair_manifest` | `{schema, project_name, engine, engine_version, structure_id_generated, units, file_inventory, missing_files, provenance, fair_checks, recommended_next_steps}` |

Validation enforces: `chemsys == "-".join(elements)`, `nelements == len(elements)`,
positive integer `composition` summing to `nsites`, `composition_reduced` equal to
the gcd reduction, `formula_pretty` equal to the reduced formula, lattice
parameters (`a..gamma`, `volume`) consistent with `lattice.matrix` (determinant),
`len(sites) == nsites`, site `xyz` equal to `abc @ matrix`, unit species occupancy,
species elements present in `elements`, and site species counts equal to
`composition`. `structure_id_generated` records whether `material_id` was
synthesized; read-back then restores `structure_id: null`.

## Commands

```bash
# Export + schema validation + lossless read-back in one call
python3 skills/data-management/fair-simulation-packager/scripts/fair_roundtrip.py \
  --manifest manifest.json --structure POSCAR --target optimade --json

# Write a standalone export, then validate/read it back later
python3 skills/data-management/fair-simulation-packager/scripts/fair_roundtrip.py \
  --manifest manifest.json --structure POSCAR --target materials-project \
  --out mp_document.json --json
python3 skills/data-management/fair-simulation-packager/scripts/fair_roundtrip.py \
  --read-back mp_document.json --target materials-project --json
```

## Validation guarantees and limits

- `export_and_verify` (export mode) runs `validate_<target>` on the produced document,
  then `import_<target>` and compares the restored manifest with the input
  recursively; `results.roundtrip.lossless` is `true` only when `mismatches` is `[]`.
- Schema checks reject missing/extra keys, wrong types, non-finite numbers, singular
  lattices, and cross-field inconsistencies listed above.
- The POSCAR is treated as a 3D-periodic, fully occupied structure; molecular or
  disordered structures are out of scope.
- No timestamps are generated (outputs are deterministic). No network calls and no
  uploads are performed; `immutable_id`, `material_id`, and `entry_id` are local
  identifiers derived from the manifest.

## Schema validation tests

- Unit tests: `tests/unit/test_fair_roundtrip.py`
- CLI integration tests: `tests/integration/test_cli_fair_roundtrip.py`
- Deterministic eval: `evals.json` case `schema_roundtrip_optimade_nomad_mp`
  (`evals/files/fair_manifest.json` + `evals/files/POSCAR`)
