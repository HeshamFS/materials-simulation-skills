import copy
import json
import math
import unittest
from pathlib import Path
from unittest import mock
from tempfile import TemporaryDirectory

from tests.unit._utils import load_module


FCC_AL_POSCAR = """Al fcc relaxation
1.0
4.05 0.0 0.0
0.0 4.05 0.0
0.0 0.0 4.05
Al
4
Direct
0.0 0.0 0.0
0.5 0.5 0.0
0.5 0.0 0.5
0.0 0.5 0.5
"""

CARTESIAN_POSCAR = """Al fcc selective dynamics
2.0
2.025 0.0 0.0
0.0 2.025 0.0
0.0 0.0 2.025
Al
2
Selective dynamics
Cartesian
0.0 0.0 0.0 T T T
1.0125 0.0 2.025 F F F
"""


def make_manifest(structure_id="mp-134", **overrides):
    manifest = {
        "project_name": "al-fcc-relax",
        "engine": "VASP",
        "engine_version": "vasp.6.4.2",
        "structure_id": structure_id,
        "units": {"energy": "eV", "length": "angstrom"},
        "file_inventory": {
            "inputs": [
                {
                    "path": "evals/files/POSCAR",
                    "exists": True,
                    "size_bytes": 121,
                    "sha256": "044bb56e1115901fa9fe3bc7687e997a8bc3cf79dc99b872dc789b845103bd87",
                }
            ],
            "outputs": [
                {
                    "path": "evals/files/OUTCAR",
                    "exists": True,
                    "size_bytes": 136,
                    "sha256": "d5beaf3c347d0945b02c6e48c60c9422c95860c8b0b8ea0cfe24cb9ab35873c5",
                }
            ],
        },
        "missing_files": [],
        "provenance": {
            "working_directory": ".",
            "manifest_schema": "materials-simulation-skills.fair-manifest.v1",
        },
        "fair_checks": {
            "has_inputs": True,
            "has_outputs": True,
            "has_units": True,
            "has_engine_version": True,
            "has_hashes_for_existing_files": True,
        },
        "recommended_next_steps": [
            "add code commit or container image digest",
            "add parser versions for derived quantities",
            "store README or notes describing the scientific intent",
        ],
    }
    manifest.update(overrides)
    return manifest


class TestPoscarParsing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module(
            "fair_roundtrip",
            "skills/data-management/fair-simulation-packager/scripts/fair_roundtrip.py",
        )

    def test_parse_direct_cubic_fcc(self):
        structure = self.mod.parse_poscar(FCC_AL_POSCAR)
        self.assertEqual(structure["nsites"], 4)
        self.assertEqual(structure["nelements"], 1)
        self.assertEqual(structure["elements"], ["Al"])
        self.assertEqual(structure["species_at_sites"], ["Al", "Al", "Al", "Al"])
        self.assertEqual(structure["chemical_formula_descriptive"], "Al4")
        self.assertEqual(structure["chemical_formula_reduced"], "Al")
        self.assertEqual(structure["composition"], {"Al": 4})
        self.assertEqual(structure["composition_reduced"], {"Al": 1})
        self.assertEqual(structure["dimension_types"], [1, 1, 1])
        self.assertEqual(structure["nperiodic_dimensions"], 3)
        self.assertEqual(structure["lattice_vectors"], [
            [4.05, 0.0, 0.0],
            [0.0, 4.05, 0.0],
            [0.0, 0.0, 4.05],
        ])
        self.assertEqual(structure["fractional_site_positions"][1], [0.5, 0.5, 0.0])
        self.assertEqual(structure["cartesian_site_positions"][1], [2.025, 2.025, 0.0])
        self.assertEqual(structure["cartesian_site_positions"][3], [0.0, 2.025, 2.025])

    def test_parse_selective_dynamics_cartesian_with_scale(self):
        structure = self.mod.parse_poscar(CARTESIAN_POSCAR)
        self.assertEqual(structure["nsites"], 2)
        self.assertEqual(structure["chemical_formula_descriptive"], "Al2")
        self.assertEqual(structure["chemical_formula_reduced"], "Al")
        # Cartesian coordinates are multiplied by the universal scale factor (2.0).
        self.assertAlmostEqual(structure["cartesian_site_positions"][1][0], 2.025, places=12)
        self.assertAlmostEqual(structure["cartesian_site_positions"][1][2], 4.05, places=12)
        self.assertAlmostEqual(structure["fractional_site_positions"][1][0], 0.5, places=12)
        self.assertAlmostEqual(structure["fractional_site_positions"][1][2], 1.0, places=12)

    def test_parse_negative_scale_sets_target_volume(self):
        text = "unit cell\n-66.430125\n1 0 0\n0 1 0\n0 0 1\nAl\n1\nDirect\n0 0 0\n"
        structure = self.mod.parse_poscar(text)
        self.assertAlmostEqual(structure["lattice_vectors"][0][0], 4.05, places=9)
        self.assertAlmostEqual(
            abs(self.mod._det3(structure["lattice_vectors"])), 66.430125, places=6
        )

    def test_parse_multi_species_formula(self):
        text = (
            "NaCl\n1.0\n5.64 0 0\n0 5.64 0\n0 0 5.64\nNa Cl\n4 4\nDirect\n"
            + "\n".join(["0 0 0"] * 8)
            + "\n"
        )
        structure = self.mod.parse_poscar(text)
        self.assertEqual(structure["elements"], ["Cl", "Na"])
        self.assertEqual(structure["nsites"], 8)
        self.assertEqual(structure["chemical_formula_descriptive"], "Cl4Na4")
        self.assertEqual(structure["chemical_formula_reduced"], "ClNa")
        self.assertEqual(structure["species_at_sites"][:4], ["Na"] * 4)
        self.assertEqual(structure["species_at_sites"][4:], ["Cl"] * 4)

    def test_rejects_truncated_poscar(self):
        with self.assertRaisesRegex(ValueError, "truncated"):
            self.mod.parse_poscar("Al\n1.0\n")

    def test_rejects_vasp4_missing_species_line(self):
        text = "VASP 4\n1.0\n4.05 0 0\n0 4.05 0\n0 0 4.05\n4\nDirect\n0 0 0\n"
        with self.assertRaisesRegex(ValueError, "VASP 5"):
            self.mod.parse_poscar(text)

    def test_rejects_non_element_species_label(self):
        text = FCC_AL_POSCAR.replace("\nAl\n4\n", "\nAl_sv\n4\n")
        with self.assertRaisesRegex(ValueError, "element symbol"):
            self.mod.parse_poscar(text)

    def test_rejects_nan_coordinate(self):
        text = FCC_AL_POSCAR.replace("0.5 0.5 0.0", "0.5 nan 0.0")
        with self.assertRaisesRegex(ValueError, "finite"):
            self.mod.parse_poscar(text)

    def test_rejects_zero_scale(self):
        text = FCC_AL_POSCAR.replace("\n1.0\n", "\n0.0\n", 1)
        with self.assertRaisesRegex(ValueError, "non-zero"):
            self.mod.parse_poscar(text)

    def test_rejects_zero_volume_lattice(self):
        text = FCC_AL_POSCAR.replace("0.0 0.0 4.05", "4.05 4.05 0.0")
        with self.assertRaisesRegex(ValueError, "zero volume"):
            self.mod.parse_poscar(text)

    def test_rejects_unknown_coordinate_mode(self):
        text = FCC_AL_POSCAR.replace("Direct", "Fancy")
        with self.assertRaisesRegex(ValueError, "Direct"):
            self.mod.parse_poscar(text)

    def test_rejects_species_count_length_mismatch(self):
        text = FCC_AL_POSCAR.replace("\nAl\n4\n", "\nAl Al\n4\n")
        with self.assertRaisesRegex(ValueError, "same length"):
            self.mod.parse_poscar(text)

    def test_rejects_negative_and_zero_counts(self):
        text = FCC_AL_POSCAR.replace("\nAl\n4\n", "\nAl\n0\n")
        with self.assertRaisesRegex(ValueError, "at least one site"):
            self.mod.parse_poscar(text)
        text = FCC_AL_POSCAR.replace("\nAl\n4\n", "\nAl\n-4\n")
        with self.assertRaisesRegex(ValueError, "non-negative"):
            self.mod.parse_poscar(text)

    def test_rejects_control_characters_and_oversized_text(self):
        with self.assertRaisesRegex(ValueError, "control characters"):
            self.mod.parse_poscar(FCC_AL_POSCAR.replace("Al fcc", "Al\x01fcc"))
        original = self.mod.MAX_POSCAR_BYTES
        try:
            self.mod.MAX_POSCAR_BYTES = 10
            with self.assertRaisesRegex(ValueError, "size limit"):
                self.mod.parse_poscar(FCC_AL_POSCAR)
        finally:
            self.mod.MAX_POSCAR_BYTES = original


class TestManifestValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module(
            "fair_roundtrip",
            "skills/data-management/fair-simulation-packager/scripts/fair_roundtrip.py",
        )

    def test_valid_manifest_passes(self):
        self.assertEqual(self.mod.validate_manifest(make_manifest()), [])

    def test_missing_and_unexpected_fields(self):
        manifest = make_manifest()
        del manifest["engine"]
        manifest["extra"] = 1
        errors = self.mod.validate_manifest(manifest)
        self.assertTrue(any("missing field(s): engine" in error for error in errors))
        self.assertTrue(any("unexpected field(s): extra" in error for error in errors))

    def test_hash_and_file_record_validation(self):
        manifest = make_manifest()
        manifest["file_inventory"]["inputs"][0]["sha256"] = "XYZ"
        manifest["file_inventory"]["outputs"][0]["size_bytes"] = -1
        errors = self.mod.validate_manifest(manifest)
        self.assertTrue(any("sha256" in error for error in errors))
        self.assertTrue(any("size_bytes" in error for error in errors))

    def test_absent_file_cannot_carry_hash_fields(self):
        manifest = make_manifest()
        manifest["file_inventory"]["outputs"] = [
            {
                "path": "evals/files/missing.tmp",
                "exists": False,
                "size_bytes": 3,
                "sha256": "0" * 64,
            }
        ]
        errors = self.mod.validate_manifest(manifest)
        self.assertTrue(any("marked absent" in error for error in errors))

    def test_missing_file_record_without_hash_is_valid(self):
        manifest = make_manifest(
            file_inventory={
                "inputs": [{"path": "planned.incar", "exists": False}],
                "outputs": [],
            },
            missing_files=["planned.incar"],
            fair_checks={
                "has_inputs": True,
                "has_outputs": False,
                "has_units": True,
                "has_engine_version": True,
                "has_hashes_for_existing_files": None,
            },
        )
        self.assertEqual(self.mod.validate_manifest(manifest), [])

    def test_control_characters_and_length_caps(self):
        manifest = make_manifest(project_name="bad\x02name")
        errors = self.mod.validate_manifest(manifest)
        self.assertTrue(any("control characters" in error for error in errors))
        manifest = make_manifest(engine="a" * (self.mod.MAX_FIELD_LEN + 1))
        errors = self.mod.validate_manifest(manifest)
        self.assertTrue(any("maximum length" in error for error in errors))

    def test_bad_schema_and_fair_checks(self):
        manifest = make_manifest()
        manifest["provenance"]["manifest_schema"] = "something.else"
        manifest["fair_checks"]["has_inputs"] = "yes"
        manifest["fair_checks"]["has_hashes_for_existing_files"] = "true"
        errors = self.mod.validate_manifest(manifest)
        self.assertTrue(any("manifest_schema" in error for error in errors))
        self.assertTrue(any("has_inputs" in error for error in errors))
        self.assertTrue(any("has_hashes_for_existing_files" in error for error in errors))

    def test_non_dict_manifest(self):
        self.assertEqual(self.mod.validate_manifest([]), ["manifest must be a JSON object"])


class TestExports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module(
            "fair_roundtrip",
            "skills/data-management/fair-simulation-packager/scripts/fair_roundtrip.py",
        )
        cls.structure = cls.mod.parse_poscar(FCC_AL_POSCAR)

    def test_export_optimade_fields(self):
        doc = self.mod.export_optimade(make_manifest(), self.structure)
        self.assertEqual(doc["data"]["id"], "mp-134")
        self.assertEqual(doc["data"]["type"], "structures")
        attrs = doc["data"]["attributes"]
        self.assertEqual(attrs["chemical_formula_descriptive"], "Al4")
        self.assertEqual(attrs["chemical_formula_reduced"], "Al")
        self.assertEqual(attrs["elements"], ["Al"])
        self.assertEqual(attrs["nelements"], 1)
        self.assertEqual(attrs["nsites"], 4)
        self.assertEqual(attrs["dimension_types"], [1, 1, 1])
        self.assertEqual(attrs["nperiodic_dimensions"], 3)
        self.assertEqual(attrs["structure_features"], [])
        self.assertEqual(attrs["immutable_id"], "mp-134")
        self.assertEqual(attrs["lattice_vectors"][0], [4.05, 0.0, 0.0])
        self.assertEqual(attrs["_mss_fair_manifest"]["schema"], self.mod.ROUNDTRIP_SCHEMA)
        self.assertEqual(self.mod.validate_optimade_document(doc), [])

    def test_export_nomad_fields(self):
        doc = self.mod.export_nomad(make_manifest(), self.structure)
        self.assertEqual(doc["entry_id"], "mp-134")
        self.assertEqual(doc["mainfile"], "mp-134.fair-manifest.json")
        self.assertEqual(doc["parser_name"], "mss-fair-roundtrip")
        self.assertEqual(doc["program_name"], "VASP")
        self.assertEqual(doc["program_version"], "vasp.6.4.2")
        self.assertEqual(doc["material_id"], "mp-134")
        self.assertEqual(doc["chemical_formula"], "Al4")
        system = doc["system"][0]
        self.assertEqual(system["system_name"], "al-fcc-relax")
        self.assertEqual(system["atom_labels"], ["Al", "Al", "Al", "Al"])
        self.assertEqual(system["atom_positions"][1], [2.025, 2.025, 0.0])
        self.assertEqual(doc["mss_fair"]["schema"], self.mod.ROUNDTRIP_SCHEMA)
        self.assertEqual(self.mod.validate_nomad_document(doc), [])

    def test_export_materials_project_fields(self):
        doc = self.mod.export_materials_project(make_manifest(), self.structure)
        self.assertEqual(doc["material_id"], "mp-134")
        self.assertEqual(doc["formula_pretty"], "Al")
        self.assertEqual(doc["chemsys"], "Al")
        self.assertEqual(doc["elements"], ["Al"])
        self.assertEqual(doc["nelements"], 1)
        self.assertEqual(doc["nsites"], 4)
        self.assertEqual(doc["composition"], {"Al": 4.0})
        self.assertEqual(doc["composition_reduced"], {"Al": 1.0})
        lattice = doc["structure"]["lattice"]
        self.assertAlmostEqual(lattice["a"], 4.05, places=12)
        self.assertAlmostEqual(lattice["b"], 4.05, places=12)
        self.assertAlmostEqual(lattice["c"], 4.05, places=12)
        self.assertAlmostEqual(lattice["alpha"], 90.0, places=9)
        self.assertAlmostEqual(lattice["beta"], 90.0, places=9)
        self.assertAlmostEqual(lattice["gamma"], 90.0, places=9)
        self.assertAlmostEqual(lattice["volume"], 66.430125, places=6)
        sites = doc["structure"]["sites"]
        self.assertEqual(len(sites), 4)
        self.assertEqual(sites[0]["species"], [{"element": "Al", "occu": 1.0}])
        self.assertEqual(sites[1]["abc"], [0.5, 0.5, 0.0])
        self.assertEqual(sites[1]["xyz"], [2.025, 2.025, 0.0])
        self.assertEqual(doc["fair_manifest"]["schema"], self.mod.ROUNDTRIP_SCHEMA)
        self.assertEqual(self.mod.validate_materials_project_document(doc), [])

    def test_materials_project_non_orthogonal_lattice_geometry(self):
        # Monoclinic-style cell: a=(3,0,0), b=(1,4,0), c=(0,0,5).
        text = "mono\n1.0\n3 0 0\n1 4 0\n0 0 5\nSi\n1\nDirect\n0.25 0.5 0.75\n"
        structure = self.mod.parse_poscar(text)
        doc = self.mod.export_materials_project(make_manifest(), structure)
        lattice = doc["structure"]["lattice"]
        self.assertAlmostEqual(lattice["a"], 3.0, places=12)
        self.assertAlmostEqual(lattice["b"], math.sqrt(17.0), places=12)
        self.assertAlmostEqual(lattice["c"], 5.0, places=12)
        self.assertAlmostEqual(lattice["alpha"], 90.0, places=9)
        self.assertAlmostEqual(lattice["gamma"], math.degrees(math.acos(1.0 / math.sqrt(17.0))), places=9)
        self.assertAlmostEqual(lattice["volume"], 60.0, places=9)
        site = doc["structure"]["sites"][0]
        self.assertAlmostEqual(site["xyz"][0], 0.25 * 3.0 + 0.5 * 1.0, places=12)
        self.assertAlmostEqual(site["xyz"][1], 0.5 * 4.0, places=12)
        self.assertAlmostEqual(site["xyz"][2], 0.75 * 5.0, places=12)
        self.assertEqual(self.mod.validate_materials_project_document(doc), [])

    def test_export_rejects_invalid_manifest_and_structure(self):
        with self.assertRaises(ValueError):
            self.mod.export_optimade({"project_name": "x"}, self.structure)
        with self.assertRaises(ValueError):
            self.mod.export_nomad(make_manifest(), {"nsites": 1})

    def test_structure_ids_without_structure_id(self):
        manifest = make_manifest(structure_id=None)
        optimade = self.mod.export_optimade(manifest, self.structure)
        self.assertNotIn("immutable_id", optimade["data"]["attributes"])
        self.assertEqual(optimade["data"]["id"], "al-fcc-relax")
        nomad = self.mod.export_nomad(manifest, self.structure)
        self.assertNotIn("material_id", nomad)
        mp = self.mod.export_materials_project(manifest, self.structure)
        self.assertEqual(mp["material_id"], "mss-al-fcc-relax")
        self.assertTrue(mp["fair_manifest"]["structure_id_generated"])

    def test_unknown_targets_rejected(self):
        with self.assertRaises(ValueError):
            self.mod.export_document(make_manifest(), "cif", self.structure)
        with self.assertRaises(ValueError):
            self.mod.validate_document({}, "cif")
        with self.assertRaises(ValueError):
            self.mod.import_document({}, "cif")


class TestRoundTrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module(
            "fair_roundtrip",
            "skills/data-management/fair-simulation-packager/scripts/fair_roundtrip.py",
        )
        cls.structure = cls.mod.parse_poscar(FCC_AL_POSCAR)

    def test_lossless_roundtrip_all_targets(self):
        manifest = make_manifest()
        for target in ("optimade", "nomad", "materials-project"):
            with self.subTest(target=target):
                payload = self.mod.export_and_verify(manifest, target, self.structure)
                self.assertEqual(payload["target"], target)
                self.assertTrue(payload["schema_checks"]["valid"])
                self.assertEqual(payload["schema_checks"]["errors"], [])
                self.assertTrue(payload["roundtrip"]["lossless"])
                self.assertEqual(payload["roundtrip"]["mismatches"], [])
                self.assertEqual(payload["roundtrip"]["restored_manifest"], manifest)
                self.assertEqual(self.mod.import_document(payload["exported"], target), manifest)

    def test_lossless_roundtrip_without_structure_id(self):
        manifest = make_manifest(structure_id=None)
        for target in ("optimade", "nomad", "materials-project"):
            with self.subTest(target=target):
                payload = self.mod.export_and_verify(manifest, target, self.structure)
                self.assertTrue(payload["roundtrip"]["lossless"])
                self.assertIsNone(payload["roundtrip"]["restored_manifest"]["structure_id"])

    def test_roundtrip_preserves_missing_file_records(self):
        manifest = make_manifest(
            file_inventory={
                "inputs": [{"path": "planned.incar", "exists": False}],
                "outputs": [
                    {
                        "path": "evals/files/OUTCAR",
                        "exists": True,
                        "size_bytes": 136,
                        "sha256": "d5beaf3c347d0945b02c6e48c60c9422c95860c8b0b8ea0cfe24cb9ab35873c5",
                    }
                ],
            },
            missing_files=["planned.incar"],
            fair_checks={
                "has_inputs": True,
                "has_outputs": True,
                "has_units": True,
                "has_engine_version": True,
                "has_hashes_for_existing_files": True,
            },
        )
        for target in ("optimade", "nomad", "materials-project"):
            with self.subTest(target=target):
                payload = self.mod.export_and_verify(manifest, target, self.structure)
                self.assertTrue(payload["roundtrip"]["lossless"])
                self.assertEqual(payload["roundtrip"]["restored_manifest"], manifest)

    def test_read_back_document_returns_manifest(self):
        manifest = make_manifest()
        for target in ("optimade", "nomad", "materials-project"):
            with self.subTest(target=target):
                doc = self.mod.export_document(manifest, target, self.structure)
                payload = self.mod.read_back_document(doc, target)
                self.assertTrue(payload["schema_checks"]["valid"])
                self.assertEqual(payload["restored_manifest"], manifest)

    def test_read_back_document_rejects_invalid_document(self):
        doc = self.mod.export_optimade(make_manifest(), self.structure)
        doc["data"]["attributes"]["nsites"] = 3
        with self.assertRaisesRegex(ValueError, "invalid optimade document"):
            self.mod.read_back_document(doc, "optimade")

    def test_diff_values_detects_nested_mismatches(self):
        left = {"a": [1, {"b": 2}], "c": True}
        right = {"a": [1, {"b": 3}], "c": True}
        self.assertEqual(self.mod._diff_values(left, right), ["a.1.b"])
        self.assertEqual(self.mod._diff_values(left, dict(left, d=1))[-1], "d")
        self.assertEqual(self.mod._diff_values({"x": 1}, {"x": "1"}), ["x"])

    def test_helpers_formula_slug_and_inverse(self):
        self.assertEqual(self.mod._formula_from_counts({"O": 2, "H": 2}), "H2O2")
        self.assertEqual(self.mod._formula_from_counts({"O": 2, "H": 2}, reduce=True), "HO")
        self.assertEqual(self.mod._formula_from_counts({"O": 1, "H": 2}), "H2O")
        self.assertEqual(self.mod._slug("MP-134"), "mp-134")
        self.assertEqual(self.mod._slug("  weird/name !!  "), "weird-name")
        self.assertEqual(self.mod._slug("", "fallback"), "fallback")
        matrix = [[3.0, 0.0, 0.0], [1.0, 4.0, 0.0], [0.0, 0.0, 5.0]]
        inverse = self.mod._inv3(matrix)
        identity = [
            [sum(matrix[i][k] * inverse[k][j] for k in range(3)) for j in range(3)]
            for i in range(3)
        ]
        for row_index in range(3):
            for column_index in range(3):
                expected = 1.0 if row_index == column_index else 0.0
                self.assertAlmostEqual(identity[row_index][column_index], expected, places=12)


class TestSchemaValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module(
            "fair_roundtrip",
            "skills/data-management/fair-simulation-packager/scripts/fair_roundtrip.py",
        )
        cls.structure = cls.mod.parse_poscar(FCC_AL_POSCAR)
        cls.optimade = cls.mod.export_optimade(make_manifest(), cls.structure)
        cls.nomad = cls.mod.export_nomad(make_manifest(), cls.structure)
        cls.mp = cls.mod.export_materials_project(make_manifest(), cls.structure)

    def test_optimade_rejects_schema_tampering(self):
        mutations = []

        def mutate(name, fn):
            doc = copy.deepcopy(self.optimade)
            fn(doc)
            mutations.append((name, doc))

        attrs = lambda doc: doc["data"]["attributes"]  # noqa: E731
        mutate("wrong type", lambda doc: doc["data"].update({"type": "references"}))
        mutate("missing id", lambda doc: doc["data"].pop("id"))
        mutate("nsites mismatch", lambda doc: attrs(doc).update({"nsites": 5}))
        mutate("unsorted elements", lambda doc: attrs(doc).update({"elements": ["Cl", "Al"], "nelements": 2}))
        mutate("nelements mismatch", lambda doc: attrs(doc).update({"nelements": 2}))
        mutate("formula mismatch", lambda doc: attrs(doc).update({"chemical_formula_descriptive": "Al3"}))
        mutate("reduced formula mismatch", lambda doc: attrs(doc).update({"chemical_formula_reduced": "Al4"}))
        mutate("nan lattice", lambda doc: attrs(doc)["lattice_vectors"][0].__setitem__(0, float("nan")))
        mutate("singular lattice", lambda doc: attrs(doc).update({"lattice_vectors": [[1, 0, 0], [2, 0, 0], [0, 0, 1]]}))
        mutate("position mismatch", lambda doc: attrs(doc)["cartesian_site_positions"].pop())
        mutate("bad species", lambda doc: attrs(doc)["species_at_sites"].__setitem__(0, "Al3+"))
        mutate("dimension types bad value", lambda doc: attrs(doc).update({"dimension_types": [1, 1, 2]}))
        mutate("nperiodic mismatch", lambda doc: attrs(doc).update({"nperiodic_dimensions": 2}))
        mutate("unknown structure feature", lambda doc: attrs(doc).update({"structure_features": ["magnetism"]}))
        mutate("bad immutable_id", lambda doc: attrs(doc).update({"immutable_id": 134}))
        mutate("missing required attr", lambda doc: attrs(doc).pop("lattice_vectors"))
        mutate("bad provider schema", lambda doc: attrs(doc)["_mss_fair_manifest"].update({"schema": "v0"}))
        mutate("provider extra key", lambda doc: attrs(doc)["_mss_fair_manifest"].update({"extra": 1}))
        mutate("provider missing engine", lambda doc: attrs(doc)["_mss_fair_manifest"].pop("engine"))
        for name, doc in mutations:
            with self.subTest(name=name):
                errors = self.mod.validate_optimade_document(doc)
                self.assertTrue(errors, msg=f"expected errors for mutation: {name}")

    def test_nomad_rejects_schema_tampering(self):
        mutations = []

        def mutate(name, fn):
            doc = copy.deepcopy(self.nomad)
            fn(doc)
            mutations.append((name, doc))

        mutate("bad parser", lambda doc: doc.update({"parser_name": "vasp"}))
        mutate("uppercase entry id", lambda doc: doc.update({"entry_id": "MP-134"}))
        mutate("empty program version", lambda doc: doc.update({"program_version": ""}))
        mutate("formula mismatch", lambda doc: doc.update({"chemical_formula": "Al5"}))
        mutate("system len 2", lambda doc: doc["system"].append(copy.deepcopy(doc["system"][0])))
        mutate("positions length mismatch", lambda doc: doc["system"][0]["atom_positions"].pop())
        mutate("bad atom label", lambda doc: doc["system"][0]["atom_labels"].__setitem__(0, "Al2"))
        mutate("nan lattice", lambda doc: doc["system"][0]["lattice_vectors"][0].__setitem__(1, float("inf")))
        mutate("missing key", lambda doc: doc.pop("mainfile"))
        mutate("missing material id is valid", lambda doc: doc.pop("material_id", None))
        mutate("bad provider schema", lambda doc: doc["mss_fair"].update({"schema": "v0"}))
        mutate("provider unexpected key", lambda doc: doc["mss_fair"].update({"project_name": "dup"}))
        mutate("bad units type", lambda doc: doc["mss_fair"].update({"units": []}))
        for name, doc in mutations:
            with self.subTest(name=name):
                errors = self.mod.validate_nomad_document(doc)
                if name == "missing material id is valid":
                    self.assertEqual(errors, [])
                else:
                    self.assertTrue(errors, msg=f"expected errors for mutation: {name}")

    def test_materials_project_rejects_schema_tampering(self):
        mutations = []

        def mutate(name, fn):
            doc = copy.deepcopy(self.mp)
            fn(doc)
            mutations.append((name, doc))

        mutate("bad chemsys", lambda doc: doc.update({"chemsys": "Na-Al"}))
        mutate("composition sum", lambda doc: doc["composition"].update({"Al": 3.0}))
        mutate("composition extra element", lambda doc: doc["composition"].update({"Fe": 1.0}))
        mutate("non-reduced composition", lambda doc: doc["composition_reduced"].update({"Al": 2.0}))
        mutate("formula pretty mismatch", lambda doc: doc.update({"formula_pretty": "Al4"}))
        mutate("lattice a mismatch", lambda doc: doc["structure"]["lattice"].update({"a": 4.5}))
        mutate("lattice volume mismatch", lambda doc: doc["structure"]["lattice"].update({"volume": 60.0}))
        mutate("lattice nan", lambda doc: doc["structure"]["lattice"]["matrix"][0].__setitem__(0, float("nan")))
        mutate("singular lattice", lambda doc: doc["structure"]["lattice"].update({"matrix": [[1, 0, 0], [2, 0, 0], [0, 0, 1]]}))
        mutate("xyz mismatch", lambda doc: doc["structure"]["sites"][1].update({"xyz": [2.025, 0.0, 0.0]}))
        mutate("site element not in elements", lambda doc: doc["structure"]["sites"][0]["species"][0].update({"element": "Fe"}))
        mutate("occupancy sum", lambda doc: doc["structure"]["sites"][0]["species"][0].update({"occu": 0.5}))
        mutate("site count mismatch", lambda doc: doc["structure"]["sites"].pop())
        mutate("missing required key", lambda doc: doc.pop("structure"))
        mutate("bad provider schema", lambda doc: doc["fair_manifest"].update({"schema": "v0"}))
        mutate("bad generated flag type", lambda doc: doc["fair_manifest"].update({"structure_id_generated": "no"}))
        mutate("generated material id prefix", lambda doc: doc["fair_manifest"].update({"structure_id_generated": True}))
        mutate("provider unexpected key", lambda doc: doc["fair_manifest"].update({"extra": True}))
        for name, doc in mutations:
            with self.subTest(name=name):
                errors = self.mod.validate_materials_project_document(doc)
                self.assertTrue(errors, msg=f"expected errors for mutation: {name}")

    def test_validator_rejects_non_dict_documents(self):
        self.assertEqual(self.mod.validate_optimade_document([]), ["OPTIMADE document must be an object with a 'data' entry object"])
        self.assertEqual(self.mod.validate_document([], "nomad"), ["NOMAD document must be a JSON object"])
        self.assertEqual(self.mod.validate_materials_project_document("x"), ["Materials Project document must be a JSON object"])

    def test_validate_structure_catches_problems(self):
        structure = self.mod.parse_poscar(FCC_AL_POSCAR)
        self.assertEqual(self.mod.validate_structure(structure), [])
        self.assertEqual(self.mod.validate_structure("x"), ["structure must be a dict"])
        broken = dict(structure)
        broken.pop("lattice_vectors")
        self.assertTrue(self.mod.validate_structure(broken))
        broken = dict(structure, chemical_formula_descriptive="Al5")
        self.assertTrue(any("does not match" in error for error in self.mod.validate_structure(broken)))
        broken = dict(structure, lattice_vectors=[[0, 0, 0], [0, 0, 0], [0, 0, 0]])
        self.assertTrue(any("non-zero volume" in error for error in self.mod.validate_structure(broken)))


    def test_materials_project_reports_a_malformed_later_matrix_row(self):
        """A bad second row is a validation error, not a crash (exit 2, not 1)."""
        doc = copy.deepcopy(self.mp)
        doc["structure"]["lattice"]["matrix"] = [[4.05, 0.0, 0.0], "bad", [0.0, 0.0, 4.05]]
        errors = self.mod.validate_materials_project_document(doc)
        self.assertIn("structure.lattice.matrix.1 must be a list of 3 numbers", errors)

    def test_materials_project_reports_a_short_later_matrix_row(self):
        doc = copy.deepcopy(self.mp)
        doc["structure"]["lattice"]["matrix"] = [[4.05, 0.0, 0.0], [0.0, 4.05], [0.0, 0.0, 4.05]]
        errors = self.mod.validate_materials_project_document(doc)
        self.assertIn("structure.lattice.matrix.1 must be a list of 3 numbers", errors)

    def test_nomad_reports_a_non_object_system_entry(self):
        """`system: ["not-a-dict"]` is a validation error, not an AttributeError."""
        doc = copy.deepcopy(self.nomad)
        doc["system"] = ["not-a-dict"]
        errors = self.mod.validate_nomad_document(doc)
        self.assertIn("system.0 must be an object", errors)


class TestFileLoading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module(
            "fair_roundtrip",
            "skills/data-management/fair-simulation-packager/scripts/fair_roundtrip.py",
        )

    def test_loads_bare_manifest_and_envelope(self):
        manifest = make_manifest()
        with TemporaryDirectory() as tmp:
            bare = Path(tmp) / "manifest.json"
            bare.write_text(json.dumps(manifest), encoding="utf-8")
            self.assertEqual(self.mod.load_manifest_file(str(bare)), manifest)
            envelope = Path(tmp) / "envelope.json"
            envelope.write_text(json.dumps({"inputs": {}, "results": {"manifest": manifest}}), encoding="utf-8")
            self.assertEqual(self.mod.load_manifest_file(str(envelope)), manifest)

    def test_rejects_nan_constant_and_invalid_json(self):
        with TemporaryDirectory() as tmp:
            nan_file = Path(tmp) / "nan.json"
            nan_file.write_text('{"value": NaN}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "non-finite JSON"):
                self.mod.load_json_file(str(nan_file), "manifest")
            bad_file = Path(tmp) / "bad.json"
            bad_file.write_text("{not json", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not valid JSON"):
                self.mod.load_json_file(str(bad_file), "manifest")
            with self.assertRaisesRegex(ValueError, "cannot read"):
                self.mod.load_json_file(str(Path(tmp) / "absent.json"), "manifest")

    def test_load_poscar_file(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "POSCAR"
            path.write_text(FCC_AL_POSCAR, encoding="utf-8")
            structure = self.mod.load_poscar_file(str(path))
            self.assertEqual(structure["nsites"], 4)


    def test_rejects_an_oversized_file_before_reading_it(self):
        """The size is checked from the filesystem, so a huge file is never read."""
        with TemporaryDirectory() as tmp:
            big = Path(tmp) / "big.json"
            big.write_bytes(b" " * (self.mod.MAX_JSON_BYTES + 1))
            huge_poscar = Path(tmp) / "POSCAR"
            huge_poscar.write_bytes(b" " * (self.mod.MAX_POSCAR_BYTES + 1))

            def refuse(_path):
                raise AssertionError("the file was read before its size was checked")

            with mock.patch.object(Path, "read_bytes", refuse):
                with self.assertRaisesRegex(ValueError, "exceeds size limit"):
                    self.mod.load_json_file(str(big), "manifest")
                with self.assertRaisesRegex(ValueError, "exceeds size limit"):
                    self.mod.load_poscar_file(str(huge_poscar))

    def test_rejects_a_directory(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "is a directory"):
                self.mod.load_json_file(tmp, "manifest")
            with self.assertRaisesRegex(ValueError, "is a directory"):
                self.mod.load_poscar_file(tmp)


if __name__ == "__main__":
    unittest.main()
