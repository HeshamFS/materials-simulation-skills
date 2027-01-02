#!/usr/bin/env python3
"""Export a FAIR manifest to OPTIMADE / NOMAD / Materials Project schemas and read it back."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


MANIFEST_SCHEMA = "materials-simulation-skills.fair-manifest.v1"
ROUNDTRIP_SCHEMA = "materials-simulation-skills.fair-roundtrip.v1"
TARGETS = ("optimade", "nomad", "materials-project")

MAX_JSON_BYTES = 5 * 1024 * 1024
MAX_POSCAR_BYTES = 4 * 1024 * 1024
MAX_FIELD_LEN = 4096
MAX_ENTRIES = 1000
MAX_SITES = 100000

ELEMENT_RE = re.compile(r"^[A-Z][a-z]?$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
SLUG_RE = re.compile(r"[^a-z0-9_-]+")
NOMAD_ENTRY_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

MANIFEST_FIELDS = (
    "project_name",
    "engine",
    "engine_version",
    "structure_id",
    "units",
    "file_inventory",
    "missing_files",
    "provenance",
    "fair_checks",
    "recommended_next_steps",
)
FAIR_CHECK_FIELDS = (
    "has_inputs",
    "has_outputs",
    "has_units",
    "has_engine_version",
    "has_hashes_for_existing_files",
)
OPTIMADE_REQUIRED_ATTRIBUTES = (
    "chemical_formula_descriptive",
    "chemical_formula_reduced",
    "elements",
    "nelements",
    "nsites",
    "lattice_vectors",
    "cartesian_site_positions",
    "species_at_sites",
    "dimension_types",
    "nperiodic_dimensions",
    "structure_features",
    "_mss_fair_manifest",
)
OPTIMADE_STRUCTURE_FEATURES = ("disorder", "assemblies", "site_offsets", "implicit_atoms")
OPTIMADE_PROVIDER_FIELDS = (
    "schema",
    "project_name",
    "engine",
    "engine_version",
    "units",
    "file_inventory",
    "missing_files",
    "provenance",
    "fair_checks",
    "recommended_next_steps",
)
NOMAD_PROVIDER_FIELDS = (
    "schema",
    "units",
    "file_inventory",
    "missing_files",
    "provenance",
    "fair_checks",
    "recommended_next_steps",
)
MP_PROVIDER_FIELDS = (
    "schema",
    "project_name",
    "engine",
    "engine_version",
    "structure_id_generated",
    "units",
    "file_inventory",
    "missing_files",
    "provenance",
    "fair_checks",
    "recommended_next_steps",
)


# --------------------------------------------------------------------------- utils


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _check_text(value: Any, where: str, errors: List[str], allow_empty: bool = False) -> bool:
    if not isinstance(value, str):
        errors.append(f"{where} must be a string")
        return False
    if not allow_empty and not value.strip():
        errors.append(f"{where} must not be empty")
        return False
    if len(value) > MAX_FIELD_LEN:
        errors.append(f"{where} exceeds maximum length ({len(value)} > {MAX_FIELD_LEN})")
        return False
    if any(ord(ch) < 32 for ch in value):
        errors.append(f"{where} contains control characters")
        return False
    return True


def _check_vector3(value: Any, where: str, errors: List[str]) -> bool:
    if not isinstance(value, list) or len(value) != 3:
        errors.append(f"{where} must be a list of 3 numbers")
        return False
    if not all(_is_number(item) for item in value):
        errors.append(f"{where} must contain only finite numbers")
        return False
    return True


def _check_vector_list(value: Any, where: str, errors: List[str]) -> bool:
    if not isinstance(value, list):
        errors.append(f"{where} must be a list")
        return False
    if len(value) > MAX_SITES:
        errors.append(f"{where} has too many entries ({len(value)} > {MAX_SITES})")
        return False
    ok = True
    for index, item in enumerate(value):
        ok = _check_vector3(item, f"{where}.{index}", errors) and ok
    return ok


def _dot(u: List[float], v: List[float]) -> float:
    return sum(a * b for a, b in zip(u, v))


def _norm(u: List[float]) -> float:
    return math.sqrt(_dot(u, u))


def _angle_deg(u: List[float], v: List[float]) -> float:
    denominator = _norm(u) * _norm(v)
    if denominator == 0.0:
        raise ValueError("zero-length lattice vector")
    cosine = max(-1.0, min(1.0, _dot(u, v) / denominator))
    return math.degrees(math.acos(cosine))


def _det3(matrix: List[List[float]]) -> float:
    return (
        matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1])
        - matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[1][2] * matrix[2][0])
        + matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0])
    )


def _inv3(matrix: List[List[float]]) -> List[List[float]]:
    det = _det3(matrix)
    if det == 0.0:
        raise ValueError("lattice vectors are singular (zero cell volume)")
    cofactors = [
        [
            (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1]) / det,
            (matrix[0][2] * matrix[2][1] - matrix[0][1] * matrix[2][2]) / det,
            (matrix[0][1] * matrix[1][2] - matrix[0][2] * matrix[1][1]) / det,
        ],
        [
            (matrix[1][2] * matrix[2][0] - matrix[1][0] * matrix[2][2]) / det,
            (matrix[0][0] * matrix[2][2] - matrix[0][2] * matrix[2][0]) / det,
            (matrix[0][2] * matrix[1][0] - matrix[0][0] * matrix[1][2]) / det,
        ],
        [
            (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0]) / det,
            (matrix[0][1] * matrix[2][0] - matrix[0][0] * matrix[2][1]) / det,
            (matrix[0][0] * matrix[1][1] - matrix[0][1] * matrix[1][0]) / det,
        ],
    ]
    return cofactors


def _vec_mat(vector: List[float], matrix: List[List[float]]) -> List[float]:
    """Row-vector times matrix: sum_i vector[i] * matrix[i][j]."""
    return [sum(vector[i] * matrix[i][j] for i in range(3)) for j in range(3)]


def _slug(value: Optional[str], fallback: str = "entry") -> str:
    raw = (value or "").lower()
    slug = SLUG_RE.sub("-", raw)
    slug = re.sub(r"-{2,}", "-", slug).strip("-_")
    slug = slug[:64].strip("-_")
    return slug or fallback


def _formula_from_counts(counts: Dict[str, int], reduce: bool = False) -> str:
    divisor = 0
    if reduce:
        for count in counts.values():
            divisor = math.gcd(divisor, count)
    divisor = divisor or 1
    parts: List[str] = []
    for element in sorted(counts):
        count = counts[element] // divisor
        if count <= 0:
            continue
        parts.append(element if count == 1 else f"{element}{count}")
    return "".join(parts)


def _composition_from_species(species: List[str]) -> Tuple[Dict[str, int], List[str]]:
    counts: Dict[str, int] = {}
    for label in species:
        counts[label] = counts.get(label, 0) + 1
    return counts, sorted(counts)


def _formula_fields(counts: Dict[str, int]) -> Dict[str, Any]:
    reduced_counts = dict(counts)
    divisor = 0
    for count in counts.values():
        divisor = math.gcd(divisor, count)
    divisor = divisor or 1
    for element in list(reduced_counts):
        reduced_counts[element] = reduced_counts[element] // divisor
    elements = sorted(counts)
    return {
        "chemical_formula_descriptive": _formula_from_counts(counts),
        "chemical_formula_reduced": _formula_from_counts(counts, reduce=True),
        "composition": {element: counts[element] for element in elements},
        "composition_reduced": {element: reduced_counts[element] for element in elements},
        "elements": elements,
        "nelements": len(elements),
    }


def _lattice_parameters(matrix: List[List[float]]) -> Dict[str, Any]:
    va, vb, vc = matrix[0], matrix[1], matrix[2]
    return {
        "a": _norm(va),
        "b": _norm(vb),
        "c": _norm(vc),
        "alpha": _angle_deg(vb, vc),
        "beta": _angle_deg(va, vc),
        "gamma": _angle_deg(va, vb),
        "volume": abs(_det3(matrix)),
        "matrix": [list(row) for row in matrix],
    }


# --------------------------------------------------------------------------- POSCAR


def parse_poscar(text: str) -> Dict[str, Any]:
    """Parse a VASP 5 POSCAR/CONTCAR string into schema-neutral structure fields."""
    if not isinstance(text, str):
        raise ValueError("POSCAR content must be text")
    if len(text.encode("utf-8")) > MAX_POSCAR_BYTES:
        raise ValueError(f"POSCAR exceeds size limit ({MAX_POSCAR_BYTES} bytes)")
    if any(ord(ch) < 32 and ch not in "\n\r\t" for ch in text):
        raise ValueError("POSCAR contains control characters")
    lines = [line.rstrip("\r") for line in text.splitlines()]
    if len(lines) < 8:
        raise ValueError("POSCAR is truncated (fewer than 8 lines)")

    scale_tokens = lines[1].split()
    if not scale_tokens:
        raise ValueError("POSCAR line 2 must contain a scale factor")
    try:
        scale = float(scale_tokens[0])
    except ValueError as exc:
        raise ValueError("POSCAR scale factor is not a number") from exc
    if not math.isfinite(scale) or scale == 0.0:
        raise ValueError("POSCAR scale factor must be finite and non-zero")

    raw_lattice: List[List[float]] = []
    for row_index in range(3):
        tokens = lines[2 + row_index].split()
        if len(tokens) != 3:
            raise ValueError(f"POSCAR lattice vector line {3 + row_index} must have 3 numbers")
        try:
            row = [float(token) for token in tokens]
        except ValueError as exc:
            raise ValueError(f"POSCAR lattice vector line {3 + row_index} is not numeric") from exc
        if not all(math.isfinite(value) for value in row):
            raise ValueError("POSCAR lattice vectors must be finite")
        raw_lattice.append(row)

    raw_volume = abs(_det3(raw_lattice))
    if raw_volume == 0.0:
        raise ValueError("POSCAR lattice vectors have zero volume")
    factor = scale if scale > 0 else (abs(scale) / raw_volume) ** (1.0 / 3.0)
    lattice = [[value * factor for value in row] for row in raw_lattice]

    species_tokens = lines[5].split()
    if not species_tokens:
        raise ValueError("POSCAR must include a species-names line (VASP 5 format)")
    if all(token.lstrip("+").isdigit() for token in species_tokens):
        raise ValueError("POSCAR must include a species-names line (VASP 5 format)")
    for label in species_tokens:
        if not ELEMENT_RE.match(label):
            raise ValueError(
                f"POSCAR species label {label!r} is not a chemical element symbol"
            )

    count_tokens = lines[6].split()
    if len(count_tokens) != len(species_tokens):
        raise ValueError("POSCAR species line and counts line must have the same length")
    try:
        counts = [int(token) for token in count_tokens]
    except ValueError as exc:
        raise ValueError("POSCAR counts line must contain integers") from exc
    if any(count < 0 for count in counts):
        raise ValueError("POSCAR counts must be non-negative")
    nsites = sum(counts)
    if nsites <= 0:
        raise ValueError("POSCAR must contain at least one site")
    if nsites > MAX_SITES:
        raise ValueError(f"POSCAR has too many sites ({nsites} > {MAX_SITES})")

    cursor = 7
    if cursor < len(lines) and lines[cursor].strip().lower().startswith("s"):
        cursor += 1
    if cursor >= len(lines):
        raise ValueError("POSCAR is missing the coordinate mode line")
    mode = lines[cursor].strip()[:1].lower()
    if mode == "d":
        direct = True
    elif mode in ("c", "k"):
        direct = False
    else:
        raise ValueError("POSCAR coordinate mode must start with 'Direct' or 'Cartesian'")
    cursor += 1

    if len(lines) < cursor + nsites:
        raise ValueError(f"POSCAR is truncated: expected {nsites} coordinate lines")
    raw_positions: List[List[float]] = []
    for site_index in range(nsites):
        tokens = lines[cursor + site_index].split()
        if len(tokens) < 3:
            raise ValueError(f"POSCAR coordinate line {site_index + 1} must have 3 numbers")
        try:
            position = [float(tokens[0]), float(tokens[1]), float(tokens[2])]
        except ValueError as exc:
            raise ValueError(f"POSCAR coordinate line {site_index + 1} is not numeric") from exc
        if not all(math.isfinite(value) for value in position):
            raise ValueError("POSCAR coordinates must be finite")
        raw_positions.append(position)

    species_at_sites: List[str] = []
    for label, count in zip(species_tokens, counts):
        species_at_sites.extend([label] * count)

    inverse = _inv3(lattice)
    if direct:
        fractional = [[0.0 if value == 0 else value for value in pos] for pos in raw_positions]
        cartesian = [_vec_mat(pos, lattice) for pos in fractional]
    else:
        cartesian = [[value * factor for value in pos] for pos in raw_positions]
        fractional = [_vec_mat(pos, inverse) for pos in cartesian]

    composition, elements = _composition_from_species(species_at_sites)
    formula = _formula_fields(composition)
    return {
        "chemical_formula_descriptive": formula["chemical_formula_descriptive"],
        "chemical_formula_reduced": formula["chemical_formula_reduced"],
        "composition": formula["composition"],
        "composition_reduced": formula["composition_reduced"],
        "elements": elements,
        "nelements": len(elements),
        "nsites": nsites,
        "lattice_vectors": lattice,
        "cartesian_site_positions": cartesian,
        "fractional_site_positions": fractional,
        "species_at_sites": species_at_sites,
        "dimension_types": [1, 1, 1],
        "nperiodic_dimensions": 3,
    }


def validate_structure(structure: Any) -> List[str]:
    """Validate a structure dict as returned by ``parse_poscar``."""
    errors: List[str] = []
    if not isinstance(structure, dict):
        return ["structure must be a dict"]
    required = (
        "chemical_formula_descriptive",
        "chemical_formula_reduced",
        "composition",
        "composition_reduced",
        "elements",
        "nelements",
        "nsites",
        "lattice_vectors",
        "cartesian_site_positions",
        "fractional_site_positions",
        "species_at_sites",
        "dimension_types",
        "nperiodic_dimensions",
    )
    missing = [key for key in required if key not in structure]
    if missing:
        return [f"structure missing field(s): {', '.join(missing)}"]
    nsites = structure["nsites"]
    if not _is_int(nsites) or nsites < 1 or nsites > MAX_SITES:
        errors.append("structure.nsites must be a positive integer within limits")
        return errors
    lattice = structure["lattice_vectors"]
    if not isinstance(lattice, list) or len(lattice) != 3:
        errors.append("structure.lattice_vectors must be a list of 3 vectors")
        return errors
    for index, row in enumerate(lattice):
        _check_vector3(row, f"structure.lattice_vectors.{index}", errors)
    if errors:
        return errors
    try:
        if abs(_det3(lattice)) == 0.0:
            errors.append("structure.lattice_vectors must have non-zero volume")
    except (IndexError, TypeError):
        errors.append("structure.lattice_vectors is malformed")
        return errors
    species = structure["species_at_sites"]
    if not isinstance(species, list) or len(species) != nsites:
        errors.append("structure.species_at_sites must have nsites entries")
    else:
        for index, label in enumerate(species):
            if not isinstance(label, str) or not ELEMENT_RE.match(label):
                errors.append(f"structure.species_at_sites.{index} is not an element symbol")
    _check_vector_list(structure["cartesian_site_positions"], "structure.cartesian_site_positions", errors)
    if isinstance(structure["cartesian_site_positions"], list) and len(structure["cartesian_site_positions"]) != nsites:
        errors.append("structure.cartesian_site_positions must have nsites entries")
    _check_vector_list(structure["fractional_site_positions"], "structure.fractional_site_positions", errors)
    if isinstance(structure["fractional_site_positions"], list) and len(structure["fractional_site_positions"]) != nsites:
        errors.append("structure.fractional_site_positions must have nsites entries")
    if isinstance(species, list) and all(isinstance(label, str) for label in species):
        counts, elements = _composition_from_species(species)
        formula = _formula_fields(counts)
        for key in ("chemical_formula_descriptive", "chemical_formula_reduced", "composition", "composition_reduced", "elements", "nelements"):
            if structure[key] != formula[key]:
                errors.append(f"structure.{key} does not match species_at_sites")
    return errors


# --------------------------------------------------------------------------- manifest


def validate_manifest(manifest: Any) -> List[str]:
    """Validate a bare fair-simulation-packager manifest (schema v1)."""
    errors: List[str] = []
    if not isinstance(manifest, dict):
        return ["manifest must be a JSON object"]
    missing = [key for key in MANIFEST_FIELDS if key not in manifest]
    if missing:
        errors.append(f"manifest missing field(s): {', '.join(missing)}")
    unexpected = sorted(set(manifest) - set(MANIFEST_FIELDS))
    if unexpected:
        errors.append(f"manifest has unexpected field(s): {', '.join(unexpected)}")
    if errors:
        return errors

    _check_text(manifest["project_name"], "manifest.project_name", errors)
    _check_text(manifest["engine"], "manifest.engine", errors)
    _check_text(manifest["engine_version"], "manifest.engine_version", errors)
    structure_id = manifest["structure_id"]
    if structure_id is not None:
        _check_text(structure_id, "manifest.structure_id", errors)

    units = manifest["units"]
    if not isinstance(units, dict):
        errors.append("manifest.units must be an object")
    else:
        if len(units) > MAX_ENTRIES:
            errors.append(f"manifest.units has too many entries ({len(units)} > {MAX_ENTRIES})")
        for key, value in units.items():
            _check_text(key, "manifest.units key", errors)
            _check_text(value, f"manifest.units.{key}", errors)

    inventory = manifest["file_inventory"]
    if not isinstance(inventory, dict) or set(inventory) != {"inputs", "outputs"}:
        errors.append("manifest.file_inventory must be an object with exactly 'inputs' and 'outputs'")
    else:
        for role in ("inputs", "outputs"):
            records = inventory[role]
            if not isinstance(records, list):
                errors.append(f"manifest.file_inventory.{role} must be a list")
                continue
            if len(records) > MAX_ENTRIES:
                errors.append(
                    f"manifest.file_inventory.{role} has too many entries ({len(records)} > {MAX_ENTRIES})"
                )
            for index, record in enumerate(records):
                where = f"manifest.file_inventory.{role}.{index}"
                if not isinstance(record, dict):
                    errors.append(f"{where} must be an object")
                    continue
                if "path" not in record or "exists" not in record:
                    errors.append(f"{where} must contain 'path' and 'exists'")
                    continue
                _check_text(record["path"], f"{where}.path", errors)
                if not isinstance(record["exists"], bool):
                    errors.append(f"{where}.exists must be a boolean")
                    continue
                allowed = {"path", "exists", "size_bytes", "sha256"}
                extra = sorted(set(record) - allowed)
                if extra:
                    errors.append(f"{where} has unexpected field(s): {', '.join(extra)}")
                if record["exists"]:
                    if not _is_int(record.get("size_bytes")) or record.get("size_bytes") < 0:
                        errors.append(f"{where}.size_bytes must be a non-negative integer")
                    sha = record.get("sha256")
                    if not isinstance(sha, str) or not HEX64_RE.match(sha):
                        errors.append(f"{where}.sha256 must be a 64-character lowercase hex digest")
                else:
                    if "sha256" in record or "size_bytes" in record:
                        errors.append(f"{where} records hash fields for a file marked absent")

    missing_files = manifest["missing_files"]
    if not isinstance(missing_files, list) or len(missing_files) > 2 * MAX_ENTRIES:
        errors.append("manifest.missing_files must be a bounded list")
    else:
        for index, path_value in enumerate(missing_files):
            _check_text(path_value, f"manifest.missing_files.{index}", errors)

    provenance = manifest["provenance"]
    if not isinstance(provenance, dict):
        errors.append("manifest.provenance must be an object")
    else:
        if set(provenance) != {"working_directory", "manifest_schema"}:
            errors.append(
                "manifest.provenance must have exactly 'working_directory' and 'manifest_schema'"
            )
        else:
            _check_text(provenance["working_directory"], "manifest.provenance.working_directory", errors)
            if provenance["manifest_schema"] != MANIFEST_SCHEMA:
                errors.append(f"manifest.provenance.manifest_schema must be {MANIFEST_SCHEMA!r}")

    checks = manifest["fair_checks"]
    if not isinstance(checks, dict):
        errors.append("manifest.fair_checks must be an object")
    else:
        if set(checks) != set(FAIR_CHECK_FIELDS):
            errors.append(f"manifest.fair_checks must have exactly: {', '.join(FAIR_CHECK_FIELDS)}")
        else:
            for key in FAIR_CHECK_FIELDS:
                value = checks[key]
                if key == "has_hashes_for_existing_files":
                    if value is not None and not isinstance(value, bool):
                        errors.append(f"manifest.fair_checks.{key} must be true, false, or null")
                elif not isinstance(value, bool):
                    errors.append(f"manifest.fair_checks.{key} must be a boolean")

    steps = manifest["recommended_next_steps"]
    if not isinstance(steps, list) or len(steps) > MAX_ENTRIES:
        errors.append("manifest.recommended_next_steps must be a bounded list")
    else:
        for index, step in enumerate(steps):
            _check_text(step, f"manifest.recommended_next_steps.{index}", errors)
    return errors


def _require_manifest(manifest: Any) -> Dict[str, Any]:
    errors = validate_manifest(manifest)
    if errors:
        raise ValueError("invalid fair manifest: " + "; ".join(errors))
    return manifest


def _require_structure(structure: Any) -> Dict[str, Any]:
    errors = validate_structure(structure)
    if errors:
        raise ValueError("invalid structure: " + "; ".join(errors))
    return structure


# --------------------------------------------------------------------------- OPTIMADE


def export_optimade(manifest: Dict[str, Any], structure: Dict[str, Any]) -> Dict[str, Any]:
    """Export a manifest + structure as an OPTIMADE v1.2 JSON:API structures response."""
    manifest = _require_manifest(manifest)
    structure = _require_structure(structure)
    structure_id = manifest["structure_id"]
    entry_id = _slug(structure_id if structure_id is not None else manifest["project_name"], "structure")
    attributes: Dict[str, Any] = {
        "chemical_formula_descriptive": structure["chemical_formula_descriptive"],
        "chemical_formula_reduced": structure["chemical_formula_reduced"],
        "elements": list(structure["elements"]),
        "nelements": structure["nelements"],
        "nsites": structure["nsites"],
        "lattice_vectors": [list(row) for row in structure["lattice_vectors"]],
        "cartesian_site_positions": [list(pos) for pos in structure["cartesian_site_positions"]],
        "species_at_sites": list(structure["species_at_sites"]),
        "dimension_types": [1, 1, 1],
        "nperiodic_dimensions": 3,
        "structure_features": [],
        "_mss_fair_manifest": {
            "schema": ROUNDTRIP_SCHEMA,
            "project_name": manifest["project_name"],
            "engine": manifest["engine"],
            "engine_version": manifest["engine_version"],
            "units": dict(manifest["units"]),
            "file_inventory": manifest["file_inventory"],
            "missing_files": list(manifest["missing_files"]),
            "provenance": dict(manifest["provenance"]),
            "fair_checks": dict(manifest["fair_checks"]),
            "recommended_next_steps": list(manifest["recommended_next_steps"]),
        },
    }
    if structure_id is not None:
        attributes["immutable_id"] = structure_id
    return {"data": {"id": entry_id, "type": "structures", "attributes": attributes}}


def _optimade_manifest(doc: Dict[str, Any]) -> Dict[str, Any]:
    attributes = doc["data"]["attributes"]
    provider = attributes["_mss_fair_manifest"]
    return {
        "project_name": provider.get("project_name"),
        "engine": provider.get("engine"),
        "engine_version": provider.get("engine_version"),
        "structure_id": attributes.get("immutable_id"),
        "units": provider.get("units"),
        "file_inventory": provider.get("file_inventory"),
        "missing_files": provider.get("missing_files"),
        "provenance": provider.get("provenance"),
        "fair_checks": provider.get("fair_checks"),
        "recommended_next_steps": provider.get("recommended_next_steps"),
    }


def validate_optimade_document(doc: Any) -> List[str]:
    """Validate the exported document against the OPTIMADE v1.2 structures entry rules."""
    errors: List[str] = []
    if not isinstance(doc, dict) or not isinstance(doc.get("data"), dict):
        return ["OPTIMADE document must be an object with a 'data' entry object"]
    entry = doc["data"]
    for key in ("id", "type", "attributes"):
        if key not in entry:
            errors.append(f"OPTIMADE data entry missing '{key}'")
    if errors:
        return errors
    _check_text(entry["id"], "data.id", errors)
    if entry["type"] != "structures":
        errors.append("data.type must be 'structures'")
    attributes = entry["attributes"]
    if not isinstance(attributes, dict):
        return errors + ["data.attributes must be an object"]
    for key in OPTIMADE_REQUIRED_ATTRIBUTES:
        if key not in attributes:
            errors.append(f"data.attributes missing required property '{key}'")
    if errors:
        return errors

    _check_text(
        attributes["chemical_formula_descriptive"],
        "data.attributes.chemical_formula_descriptive",
        errors,
    )
    _check_text(
        attributes["chemical_formula_reduced"],
        "data.attributes.chemical_formula_reduced",
        errors,
    )
    elements = attributes["elements"]
    if not isinstance(elements, list) or not elements:
        errors.append("data.attributes.elements must be a non-empty list")
    else:
        for index, element in enumerate(elements):
            if not isinstance(element, str) or not ELEMENT_RE.match(element):
                errors.append(f"data.attributes.elements.{index} is not an element symbol")
        if elements != sorted(set(elements)):
            errors.append("data.attributes.elements must be sorted and unique")
    nelements = attributes["nelements"]
    if not _is_int(nelements) or nelements < 1:
        errors.append("data.attributes.nelements must be a positive integer")
    elif isinstance(elements, list) and nelements != len(elements):
        errors.append("data.attributes.nelements must equal len(elements)")

    nsites = attributes["nsites"]
    if not _is_int(nsites) or nsites < 1 or nsites > MAX_SITES:
        errors.append("data.attributes.nsites must be a positive integer within limits")
        return errors

    lattice = attributes["lattice_vectors"]
    if not isinstance(lattice, list) or len(lattice) != 3:
        errors.append("data.attributes.lattice_vectors must be a list of 3 vectors")
    else:
        rows_ok = True
        for index, row in enumerate(lattice):
            rows_ok = _check_vector3(
                row, f"data.attributes.lattice_vectors.{index}", errors
            ) and rows_ok
        if rows_ok:
            try:
                if abs(_det3(lattice)) == 0.0:
                    errors.append("data.attributes.lattice_vectors must have non-zero volume")
            except (TypeError, IndexError):
                errors.append("data.attributes.lattice_vectors is malformed")

    positions = attributes["cartesian_site_positions"]
    if _check_vector_list(positions, "data.attributes.cartesian_site_positions", errors):
        if len(positions) != nsites:
            errors.append("data.attributes.cartesian_site_positions must have nsites entries")

    species = attributes["species_at_sites"]
    if not isinstance(species, list) or len(species) != nsites:
        errors.append("data.attributes.species_at_sites must have nsites entries")
    else:
        for index, label in enumerate(species):
            if not isinstance(label, str) or not ELEMENT_RE.match(label):
                errors.append(f"data.attributes.species_at_sites.{index} is not an element symbol")

    dimension_types = attributes["dimension_types"]
    if attributes["nperiodic_dimensions"] is None or not _is_int(attributes["nperiodic_dimensions"]):
        errors.append("data.attributes.nperiodic_dimensions must be an integer")
    if not isinstance(dimension_types, list) or len(dimension_types) != 3:
        errors.append("data.attributes.dimension_types must be a list of 3 integers")
    elif not all(_is_int(item) and item in (0, 1) for item in dimension_types):
        errors.append("data.attributes.dimension_types entries must be 0 or 1")
    elif _is_int(attributes["nperiodic_dimensions"]) and attributes["nperiodic_dimensions"] != sum(dimension_types):
        errors.append("data.attributes.nperiodic_dimensions must equal sum(dimension_types)")

    features = attributes["structure_features"]
    if not isinstance(features, list):
        errors.append("data.attributes.structure_features must be a list")
    else:
        for feature in features:
            if not isinstance(feature, str) or feature not in OPTIMADE_STRUCTURE_FEATURES:
                errors.append(f"data.attributes.structure_features has unknown feature {feature!r}")

    if "immutable_id" in attributes:
        _check_text(attributes["immutable_id"], "data.attributes.immutable_id", errors)

    if isinstance(species, list) and species and all(
        isinstance(label, str) and ELEMENT_RE.match(label) for label in species
    ):
        counts, expected_elements = _composition_from_species(species)
        formula = _formula_fields(counts)
        if attributes["chemical_formula_descriptive"] != formula["chemical_formula_descriptive"]:
            errors.append("data.attributes.chemical_formula_descriptive disagrees with species_at_sites")
        if attributes["chemical_formula_reduced"] != formula["chemical_formula_reduced"]:
            errors.append("data.attributes.chemical_formula_reduced disagrees with species_at_sites")
        if elements != expected_elements:
            errors.append("data.attributes.elements disagrees with species_at_sites")
        if nelements != len(expected_elements):
            errors.append("data.attributes.nelements disagrees with species_at_sites")

    provider = attributes["_mss_fair_manifest"]
    if not isinstance(provider, dict):
        errors.append("data.attributes._mss_fair_manifest must be an object")
    else:
        if set(provider) != set(OPTIMADE_PROVIDER_FIELDS):
            errors.append(
                "_mss_fair_manifest must have exactly: "
                + ", ".join(OPTIMADE_PROVIDER_FIELDS)
            )
        elif provider.get("schema") != ROUNDTRIP_SCHEMA:
            errors.append(f"_mss_fair_manifest.schema must be {ROUNDTRIP_SCHEMA!r}")
        else:
            for error in validate_manifest(_optimade_manifest(doc)):
                errors.append(f"_mss_fair_manifest: {error}")
    return errors


def import_optimade(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Read an exported OPTIMADE document back into a bare fair manifest."""
    errors = validate_optimade_document(doc)
    if errors:
        raise ValueError("invalid OPTIMADE document: " + "; ".join(errors))
    return _optimade_manifest(doc)


# --------------------------------------------------------------------------- NOMAD


def export_nomad(manifest: Dict[str, Any], structure: Dict[str, Any]) -> Dict[str, Any]:
    """Export a manifest + structure as a NOMAD archive-style entry document."""
    manifest = _require_manifest(manifest)
    structure = _require_structure(structure)
    structure_id = manifest["structure_id"]
    entry_id = _slug(structure_id if structure_id is not None else manifest["project_name"], "entry")
    doc: Dict[str, Any] = {
        "entry_id": entry_id,
        "mainfile": f"{entry_id}.fair-manifest.json",
        "parser_name": "mss-fair-roundtrip",
        "program_name": manifest["engine"],
        "program_version": manifest["engine_version"],
        "chemical_formula": structure["chemical_formula_descriptive"],
        "system": [
            {
                "system_name": manifest["project_name"],
                "lattice_vectors": [list(row) for row in structure["lattice_vectors"]],
                "atom_labels": list(structure["species_at_sites"]),
                "atom_positions": [list(pos) for pos in structure["cartesian_site_positions"]],
            }
        ],
        "mss_fair": {
            "schema": ROUNDTRIP_SCHEMA,
            "units": dict(manifest["units"]),
            "file_inventory": manifest["file_inventory"],
            "missing_files": list(manifest["missing_files"]),
            "provenance": dict(manifest["provenance"]),
            "fair_checks": dict(manifest["fair_checks"]),
            "recommended_next_steps": list(manifest["recommended_next_steps"]),
        },
    }
    if structure_id is not None:
        doc["material_id"] = structure_id
    return doc


def _nomad_manifest(doc: Dict[str, Any]) -> Dict[str, Any]:
    provider = doc["mss_fair"]
    system = doc["system"][0]
    return {
        "project_name": system.get("system_name"),
        "engine": doc.get("program_name"),
        "engine_version": doc.get("program_version"),
        "structure_id": doc.get("material_id"),
        "units": provider.get("units"),
        "file_inventory": provider.get("file_inventory"),
        "missing_files": provider.get("missing_files"),
        "provenance": provider.get("provenance"),
        "fair_checks": provider.get("fair_checks"),
        "recommended_next_steps": provider.get("recommended_next_steps"),
    }


def validate_nomad_document(doc: Any) -> List[str]:
    """Validate the exported NOMAD archive-style entry subset."""
    errors: List[str] = []
    if not isinstance(doc, dict):
        return ["NOMAD document must be a JSON object"]
    required = (
        "entry_id",
        "mainfile",
        "parser_name",
        "program_name",
        "program_version",
        "chemical_formula",
        "system",
        "mss_fair",
    )
    for key in required:
        if key not in doc:
            errors.append(f"NOMAD document missing '{key}'")
    if errors:
        return errors

    entry_id = doc["entry_id"]
    if not isinstance(entry_id, str) or not NOMAD_ENTRY_ID_RE.match(entry_id):
        errors.append("entry_id must match ^[a-z0-9][a-z0-9_-]{0,63}$")
    _check_text(doc["mainfile"], "mainfile", errors)
    if doc["parser_name"] != "mss-fair-roundtrip":
        errors.append("parser_name must be 'mss-fair-roundtrip'")
    _check_text(doc["program_name"], "program_name", errors)
    _check_text(doc["program_version"], "program_version", errors)
    _check_text(doc["chemical_formula"], "chemical_formula", errors)
    if "material_id" in doc:
        _check_text(doc["material_id"], "material_id", errors)

    systems = doc["system"]
    if not isinstance(systems, list) or len(systems) != 1:
        errors.append("system must be a list with exactly one system entry")
        systems = []
    for index, system in enumerate(systems):
        where = f"system.{index}"
        if not isinstance(system, dict):
            errors.append(f"{where} must be an object")
            continue
        for key in ("system_name", "lattice_vectors", "atom_labels", "atom_positions"):
            if key not in system:
                errors.append(f"{where} missing '{key}'")
        if any(key not in system for key in ("system_name", "lattice_vectors", "atom_labels", "atom_positions")):
            continue
        _check_text(system["system_name"], f"{where}.system_name", errors)
        lattice = system["lattice_vectors"]
        if not isinstance(lattice, list) or len(lattice) != 3:
            errors.append(f"{where}.lattice_vectors must be a list of 3 vectors")
        else:
            rows_ok = True
            for row_index, row in enumerate(lattice):
                rows_ok = (
                    _check_vector3(row, f"{where}.lattice_vectors.{row_index}", errors)
                    and rows_ok
                )
            if rows_ok:
                try:
                    if abs(_det3(lattice)) == 0.0:
                        errors.append(f"{where}.lattice_vectors must have non-zero volume")
                except (TypeError, IndexError):
                    errors.append(f"{where}.lattice_vectors is malformed")
        labels = system["atom_labels"]
        positions = system["atom_positions"]
        if not isinstance(labels, list) or not labels:
            errors.append(f"{where}.atom_labels must be a non-empty list")
            labels = []
        for label_index, label in enumerate(labels):
            if not isinstance(label, str) or not ELEMENT_RE.match(label):
                errors.append(f"{where}.atom_labels.{label_index} is not an element symbol")
        if _check_vector_list(positions, f"{where}.atom_positions", errors):
            if len(positions) != len(labels):
                errors.append(f"{where}.atom_positions must have the same length as atom_labels")
        if labels and all(isinstance(label, str) and ELEMENT_RE.match(label) for label in labels):
            counts, _ = _composition_from_species(labels)
            expected_formula = _formula_from_counts(counts)
            if doc["chemical_formula"] != expected_formula:
                errors.append("chemical_formula disagrees with system[0].atom_labels")

    provider = doc["mss_fair"]
    if not isinstance(provider, dict):
        errors.append("mss_fair must be an object")
    else:
        if set(provider) != set(NOMAD_PROVIDER_FIELDS):
            errors.append("mss_fair must have exactly: " + ", ".join(NOMAD_PROVIDER_FIELDS))
        elif provider.get("schema") != ROUNDTRIP_SCHEMA:
            errors.append(f"mss_fair.schema must be {ROUNDTRIP_SCHEMA!r}")
        elif (
            isinstance(doc.get("system"), list)
            and len(doc["system"]) == 1
            and isinstance(doc["system"][0], dict)
        ):
            for error in validate_manifest(_nomad_manifest(doc)):
                errors.append(f"mss_fair: {error}")
    return errors


def import_nomad(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Read an exported NOMAD archive-style entry back into a bare fair manifest."""
    errors = validate_nomad_document(doc)
    if errors:
        raise ValueError("invalid NOMAD document: " + "; ".join(errors))
    return _nomad_manifest(doc)


# --------------------------------------------------------------------------- Materials Project


def export_materials_project(manifest: Dict[str, Any], structure: Dict[str, Any]) -> Dict[str, Any]:
    """Export a manifest + structure as a Materials Project API document."""
    manifest = _require_manifest(manifest)
    structure = _require_structure(structure)
    structure_id = manifest["structure_id"]
    generated = structure_id is None
    material_id = (
        structure_id
        if structure_id is not None
        else f"mss-{_slug(manifest['project_name'], 'structure')}"
    )
    composition = {element: float(count) for element, count in structure["composition"].items()}
    composition_reduced = {
        element: float(count) for element, count in structure["composition_reduced"].items()
    }
    sites: List[Dict[str, Any]] = []
    for index, label in enumerate(structure["species_at_sites"]):
        sites.append(
            {
                "species": [{"element": label, "occu": 1.0}],
                "abc": list(structure["fractional_site_positions"][index]),
                "xyz": list(structure["cartesian_site_positions"][index]),
                "label": label,
            }
        )
    return {
        "material_id": material_id,
        "formula_pretty": structure["chemical_formula_reduced"],
        "chemsys": "-".join(structure["elements"]),
        "elements": list(structure["elements"]),
        "nelements": structure["nelements"],
        "nsites": structure["nsites"],
        "composition": composition,
        "composition_reduced": composition_reduced,
        "structure": {
            "lattice": _lattice_parameters(structure["lattice_vectors"]),
            "sites": sites,
        },
        "fair_manifest": {
            "schema": ROUNDTRIP_SCHEMA,
            "project_name": manifest["project_name"],
            "engine": manifest["engine"],
            "engine_version": manifest["engine_version"],
            "structure_id_generated": generated,
            "units": dict(manifest["units"]),
            "file_inventory": manifest["file_inventory"],
            "missing_files": list(manifest["missing_files"]),
            "provenance": dict(manifest["provenance"]),
            "fair_checks": dict(manifest["fair_checks"]),
            "recommended_next_steps": list(manifest["recommended_next_steps"]),
        },
    }


def _mp_manifest(doc: Dict[str, Any]) -> Dict[str, Any]:
    provider = doc["fair_manifest"]
    generated = provider.get("structure_id_generated")
    structure_id = None if generated is True else doc.get("material_id")
    return {
        "project_name": provider.get("project_name"),
        "engine": provider.get("engine"),
        "engine_version": provider.get("engine_version"),
        "structure_id": structure_id,
        "units": provider.get("units"),
        "file_inventory": provider.get("file_inventory"),
        "missing_files": provider.get("missing_files"),
        "provenance": provider.get("provenance"),
        "fair_checks": provider.get("fair_checks"),
        "recommended_next_steps": provider.get("recommended_next_steps"),
    }


def validate_materials_project_document(doc: Any) -> List[str]:
    """Validate the exported Materials Project API document subset."""
    errors: List[str] = []
    if not isinstance(doc, dict):
        return ["Materials Project document must be a JSON object"]
    required = (
        "material_id",
        "formula_pretty",
        "chemsys",
        "elements",
        "nelements",
        "nsites",
        "composition",
        "composition_reduced",
        "structure",
        "fair_manifest",
    )
    for key in required:
        if key not in doc:
            errors.append(f"Materials Project document missing '{key}'")
    if errors:
        return errors

    _check_text(doc["material_id"], "material_id", errors)
    _check_text(doc["formula_pretty"], "formula_pretty", errors)
    _check_text(doc["chemsys"], "chemsys", errors)
    elements = doc["elements"]
    if not isinstance(elements, list) or not elements:
        errors.append("elements must be a non-empty list")
        elements = []
    else:
        for index, element in enumerate(elements):
            if not isinstance(element, str) or not ELEMENT_RE.match(element):
                errors.append(f"elements.{index} is not an element symbol")
        if elements != sorted(set(elements)):
            errors.append("elements must be sorted and unique")
    nelements = doc["nelements"]
    if not _is_int(nelements) or nelements != len(elements):
        errors.append("nelements must be an integer equal to len(elements)")
    nsites = doc["nsites"]
    if not _is_int(nsites) or nsites < 1 or nsites > MAX_SITES:
        errors.append("nsites must be a positive integer within limits")
        return errors
    if elements and doc["chemsys"] != "-".join(elements):
        errors.append("chemsys must be the sorted elements joined by '-'")

    composition = doc["composition"]
    composition_reduced = doc["composition_reduced"]
    valid_inventory = True
    if not isinstance(composition, dict) or not isinstance(composition_reduced, dict):
        errors.append("composition and composition_reduced must be objects")
        valid_inventory = False
    else:
        if sorted(composition) != elements:
            errors.append("composition keys must equal elements")
            valid_inventory = False
        if sorted(composition_reduced) != elements:
            errors.append("composition_reduced keys must equal elements")
            valid_inventory = False
        if valid_inventory:
            total = 0.0
            for element in elements:
                value = composition[element]
                if not _is_number(value) or value <= 0 or float(value) != int(value):
                    errors.append(f"composition.{element} must be a positive integer count")
                    valid_inventory = False
                    continue
                total += float(value)
                reduced = composition_reduced[element]
                if not _is_number(reduced) or reduced <= 0 or float(reduced) != int(reduced):
                    errors.append(f"composition_reduced.{element} must be a positive integer")
                    valid_inventory = False
            if valid_inventory and not math.isclose(total, float(nsites), rel_tol=0.0, abs_tol=1e-9):
                errors.append("composition counts must sum to nsites")
                valid_inventory = False
            if valid_inventory:
                counts = {element: int(composition[element]) for element in elements}
                reduced_counts = {element: int(composition_reduced[element]) for element in elements}
                expected = _formula_fields(counts)
                if reduced_counts != expected["composition_reduced"]:
                    errors.append("composition_reduced must be the gcd-reduced composition")
                    valid_inventory = False
                if doc["formula_pretty"] != expected["chemical_formula_reduced"]:
                    errors.append("formula_pretty must equal the reduced formula")

    structure = doc["structure"]
    matrix: Optional[List[List[float]]] = None
    if not isinstance(structure, dict):
        errors.append("structure must be an object")
    else:
        for key in ("lattice", "sites"):
            if key not in structure:
                errors.append(f"structure missing '{key}'")
        lattice = structure.get("lattice")
        if not isinstance(lattice, dict):
            errors.append("structure.lattice must be an object")
        else:
            lattice_keys = ("a", "b", "c", "alpha", "beta", "gamma", "volume", "matrix")
            for key in lattice_keys:
                if key not in lattice:
                    errors.append(f"structure.lattice missing '{key}'")
            if all(key in lattice for key in lattice_keys):
                for key in ("a", "b", "c", "alpha", "beta", "gamma", "volume"):
                    if not _is_number(lattice[key]):
                        errors.append(f"structure.lattice.{key} must be a finite number")
                matrix_candidate = lattice["matrix"]
                if not isinstance(matrix_candidate, list) or len(matrix_candidate) != 3:
                    errors.append("structure.lattice.matrix must be a list of 3 vectors")
                else:
                    matrix_ok = True
                    for row_index, row in enumerate(matrix_candidate):
                        matrix_ok = (
                            _check_vector3(
                                row, f"structure.lattice.matrix.{row_index}", errors
                            )
                            and matrix_ok
                        )
                    # Only once every row is known to be a vector: a malformed
                    # later row used to reach the lattice maths first and crash.
                    if matrix_ok:
                        matrix = matrix_candidate
                        try:
                            expected_lattice = _lattice_parameters(matrix_candidate)
                        except ValueError as exc:
                            errors.append(f"structure.lattice.matrix is singular: {exc}")
                        else:
                            for key in ("a", "b", "c", "alpha", "beta", "gamma", "volume"):
                                actual = lattice[key]
                                if _is_number(actual) and not math.isclose(
                                    float(actual),
                                    float(expected_lattice[key]),
                                    rel_tol=1e-6,
                                    abs_tol=1e-6,
                                ):
                                    errors.append(
                                        f"structure.lattice.{key} disagrees with lattice.matrix"
                                    )
        sites = structure.get("sites")
        if not isinstance(sites, list):
            errors.append("structure.sites must be a list")
        elif len(sites) != nsites:
            errors.append("structure.sites must have nsites entries")
        else:
            site_counts: Dict[str, int] = {}
            site_errors_before = len(errors)
            for index, site in enumerate(sites):
                where = f"structure.sites.{index}"
                if not isinstance(site, dict):
                    errors.append(f"{where} must be an object")
                    continue
                for key in ("species", "abc", "xyz", "label"):
                    if key not in site:
                        errors.append(f"{where} missing '{key}'")
                species = site.get("species")
                occupancy_total = 0.0
                if not isinstance(species, list) or not species:
                    errors.append(f"{where}.species must be a non-empty list")
                else:
                    for species_index, item in enumerate(species):
                        if not isinstance(item, dict):
                            errors.append(f"{where}.species.{species_index} must be an object")
                            continue
                        element = item.get("element")
                        if not isinstance(element, str) or not ELEMENT_RE.match(element):
                            errors.append(f"{where}.species.{species_index}.element is invalid")
                        elif element not in elements:
                            errors.append(f"{where}.species.{species_index}.element not in elements")
                        else:
                            site_counts[element] = site_counts.get(element, 0) + 1
                        occu = item.get("occu")
                        if not _is_number(occu) or float(occu) <= 0:
                            errors.append(f"{where}.species.{species_index}.occu must be positive")
                        else:
                            occupancy_total += float(occu)
                if species and not math.isclose(occupancy_total, 1.0, rel_tol=0.0, abs_tol=1e-6):
                    errors.append(f"{where}.species occupancies must sum to 1")
                abc = site.get("abc")
                xyz = site.get("xyz")
                abc_ok = _check_vector3(abc, f"{where}.abc", errors)
                xyz_ok = _check_vector3(xyz, f"{where}.xyz", errors)
                if matrix is not None and abc_ok and xyz_ok:
                    expected_xyz = _vec_mat(abc, matrix)
                    for axis in range(3):
                        if not math.isclose(
                            float(xyz[axis]), float(expected_xyz[axis]), rel_tol=1e-6, abs_tol=1e-6
                        ):
                            errors.append(f"{where}.xyz disagrees with abc @ lattice.matrix")
                            break
                _check_text(site.get("label"), f"{where}.label", errors)
            if len(errors) == site_errors_before and valid_inventory:
                expected_counts = {element: int(composition[element]) for element in elements}
                if site_counts != expected_counts:
                    errors.append("structure.sites species counts disagree with composition")

    provider = doc["fair_manifest"]
    if not isinstance(provider, dict):
        errors.append("fair_manifest must be an object")
    else:
        if set(provider) != set(MP_PROVIDER_FIELDS):
            errors.append("fair_manifest must have exactly: " + ", ".join(MP_PROVIDER_FIELDS))
        elif provider.get("schema") != ROUNDTRIP_SCHEMA:
            errors.append(f"fair_manifest.schema must be {ROUNDTRIP_SCHEMA!r}")
        elif not isinstance(provider.get("structure_id_generated"), bool):
            errors.append("fair_manifest.structure_id_generated must be a boolean")
        elif provider.get("structure_id_generated") is True and not doc["material_id"].startswith("mss-"):
            errors.append("generated material_id must start with 'mss-'")
        else:
            for error in validate_manifest(_mp_manifest(doc)):
                errors.append(f"fair_manifest: {error}")
    return errors


def import_materials_project(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Read an exported Materials Project document back into a bare fair manifest."""
    errors = validate_materials_project_document(doc)
    if errors:
        raise ValueError("invalid Materials Project document: " + "; ".join(errors))
    return _mp_manifest(doc)


# --------------------------------------------------------------------------- dispatch


def export_document(
    manifest: Dict[str, Any], target: str, structure: Dict[str, Any]
) -> Dict[str, Any]:
    if target == "optimade":
        return export_optimade(manifest, structure)
    if target == "nomad":
        return export_nomad(manifest, structure)
    if target == "materials-project":
        return export_materials_project(manifest, structure)
    raise ValueError(f"unknown target {target!r}; expected one of {', '.join(TARGETS)}")


def validate_document(doc: Any, target: str) -> List[str]:
    if target == "optimade":
        return validate_optimade_document(doc)
    if target == "nomad":
        return validate_nomad_document(doc)
    if target == "materials-project":
        return validate_materials_project_document(doc)
    raise ValueError(f"unknown target {target!r}; expected one of {', '.join(TARGETS)}")


def import_document(doc: Dict[str, Any], target: str) -> Dict[str, Any]:
    if target == "optimade":
        return import_optimade(doc)
    if target == "nomad":
        return import_nomad(doc)
    if target == "materials-project":
        return import_materials_project(doc)
    raise ValueError(f"unknown target {target!r}; expected one of {', '.join(TARGETS)}")


def _diff_values(original: Any, restored: Any, prefix: str = "") -> List[str]:
    mismatches: List[str] = []
    if type(original) is not type(restored) and not (
        _is_number(original) and _is_number(restored)
    ):
        mismatches.append(prefix or "<root>")
        return mismatches
    if isinstance(original, dict):
        for key in sorted(set(original) | set(restored)):
            child = f"{prefix}.{key}" if prefix else key
            if key not in original or key not in restored:
                mismatches.append(child)
            else:
                mismatches.extend(_diff_values(original[key], restored[key], child))
    elif isinstance(original, list):
        if len(original) != len(restored):
            mismatches.append(prefix or "<root>")
        else:
            for index, (left, right) in enumerate(zip(original, restored)):
                mismatches.extend(_diff_values(left, right, f"{prefix}.{index}"))
    elif original != restored:
        mismatches.append(prefix or "<root>")
    return mismatches


def export_and_verify(
    manifest: Dict[str, Any], target: str, structure: Dict[str, Any]
) -> Dict[str, Any]:
    """Export, validate the exported document, read it back, and report losses."""
    manifest = _require_manifest(manifest)
    doc = export_document(manifest, target, structure)
    errors = validate_document(doc, target)
    if errors:
        raise ValueError("exported document failed schema validation: " + "; ".join(errors))
    restored = import_document(doc, target)
    mismatches = _diff_values(manifest, restored)
    return {
        "target": target,
        "exported": doc,
        "schema_checks": {"valid": True, "errors": []},
        "roundtrip": {
            "lossless": not mismatches,
            "mismatches": mismatches,
            "restored_manifest": restored,
        },
    }


def read_back_document(doc: Dict[str, Any], target: str) -> Dict[str, Any]:
    """Validate an exported schema document and restore the bare fair manifest."""
    errors = validate_document(doc, target)
    if errors:
        raise ValueError("invalid " + target + " document: " + "; ".join(errors))
    restored = import_document(doc, target)
    return {
        "target": target,
        "schema_checks": {"valid": True, "errors": []},
        "restored_manifest": restored,
    }


def _reject_json_constant(constant: str) -> None:
    raise ValueError(f"non-finite JSON number {constant} is not allowed")


def _reject_oversized(path: Path, path_value: str, what: str, limit: int) -> None:
    """Refuse a directory or an oversized file before its bytes are read."""
    try:
        if path.is_dir():
            raise ValueError(f"{what} {path_value} is a directory")
        size = path.stat().st_size
    except OSError as exc:
        raise ValueError(f"cannot read {what} {path_value}: {exc.strerror or exc}") from exc
    if size > limit:
        raise ValueError(f"{what} exceeds size limit ({size} > {limit} bytes)")


def load_json_file(path_value: str, what: str) -> Any:
    path = Path(path_value)
    _reject_oversized(path, path_value, what, MAX_JSON_BYTES)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"cannot read {what} {path_value}: {exc.strerror or exc}") from exc
    if len(raw) > MAX_JSON_BYTES:
        raise ValueError(f"{what} exceeds size limit ({len(raw)} > {MAX_JSON_BYTES} bytes)")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{what} is not valid UTF-8") from exc
    try:
        return json.loads(text, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{what} is not valid JSON: {exc.msg}") from exc


def load_manifest_file(path_value: str) -> Dict[str, Any]:
    """Load a bare manifest or the ``--json`` envelope from fair_packager.py."""
    data = load_json_file(path_value, "manifest")
    if (
        isinstance(data, dict)
        and "results" in data
        and isinstance(data["results"], dict)
        and "manifest" in data["results"]
        and "project_name" not in data
    ):
        data = data["results"]["manifest"]
    return data


def load_poscar_file(path_value: str) -> Dict[str, Any]:
    path = Path(path_value)
    _reject_oversized(path, path_value, "structure file", MAX_POSCAR_BYTES)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"cannot read structure file {path_value}: {exc.strerror or exc}") from exc
    if len(raw) > MAX_POSCAR_BYTES:
        raise ValueError(f"structure file exceeds size limit ({len(raw)} > {MAX_POSCAR_BYTES} bytes)")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("structure file is not valid UTF-8") from exc
    return parse_poscar(text)


# --------------------------------------------------------------------------- CLI


def payload_notes(payload: Dict[str, Any]) -> List[str]:
    """What the results do not say in a field of their own."""
    notes: List[str] = []
    roundtrip = payload.get("roundtrip")
    if isinstance(roundtrip, dict):
        if roundtrip.get("lossless"):
            notes.append("the exported document reads back to the manifest without loss")
        else:
            notes.append(
                "the exported document does not carry every manifest field: "
                f"{len(roundtrip.get('mismatches', []))} field(s) differ"
            )
    if "restored_manifest" in payload:
        notes.append("the manifest was restored from the document given to --read-back")
    return notes


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--manifest",
        help="Bare fair manifest JSON (or fair_packager.py --json envelope) to export",
    )
    source.add_argument(
        "--read-back",
        help="Previously exported OPTIMADE/NOMAD/Materials Project JSON to validate and read back",
    )
    parser.add_argument("--target", choices=TARGETS, required=True, help="Target schema")
    parser.add_argument(
        "--structure",
        help="POSCAR/CONTCAR file supplying the structure fields (required with --manifest)",
    )
    parser.add_argument("--out", help="Write the exported schema document to this path")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.manifest is not None:
            manifest = load_manifest_file(args.manifest)
            if not args.structure:
                raise ValueError("--structure POSCAR is required when exporting from --manifest")
            structure = load_poscar_file(args.structure)
            payload = export_and_verify(manifest, args.target, structure)
            if args.out:
                out_path = Path(args.out)
                if len(str(out_path)) > MAX_FIELD_LEN or any(
                    ord(ch) < 32 for ch in str(out_path)
                ):
                    raise ValueError("--out path is invalid")
                try:
                    out_path.write_text(
                        json.dumps(payload["exported"], indent=2, sort_keys=True, allow_nan=False) + "\n",
                        encoding="utf-8",
                    )
                except OSError as exc:
                    print(f"error writing --out file: {exc}", file=sys.stderr)
                    return 1
            inputs = {
                "mode": "export",
                "target": args.target,
                "manifest": args.manifest,
                "structure": args.structure,
                "out": args.out,
            }
        else:
            if args.out:
                raise ValueError("--out is only valid with --manifest")
            if args.structure:
                raise ValueError("--structure is only valid with --manifest")
            doc = load_json_file(args.read_back, "exported document")
            payload = read_back_document(doc, args.target)
            inputs = {"mode": "read-back", "target": args.target, "read_back": args.read_back}
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        if args.json:
            print(json.dumps({"error": str(exc)}, indent=2, sort_keys=True, allow_nan=False))
        return 2

    if args.json:
        print(
            json.dumps(
                {"inputs": inputs, "results": payload, "notes": payload_notes(payload)},
                indent=2,
                sort_keys=True,
                allow_nan=False,
            )
        )
    else:
        checks = payload["schema_checks"]
        if "roundtrip" in payload:
            state = "lossless" if payload["roundtrip"]["lossless"] else "LOSSY"
            print(
                f"{args.target}: schema valid={checks['valid']}, round-trip {state}, "
                f"mismatches={len(payload['roundtrip']['mismatches'])}"
            )
        else:
            print(f"{args.target}: schema valid={checks['valid']}, manifest restored")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
