import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "data-management" / "fair-simulation-packager"
SCRIPTS = SKILL_DIR / "scripts"
POSCAR = SKILL_DIR / "evals" / "files" / "POSCAR"


class TestCliFairRoundtrip(unittest.TestCase):
    def run_cmd(self, args, cwd=ROOT):
        return subprocess.run(
            [sys.executable, *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )

    def build_manifest(self, tmp: Path) -> Path:
        manifest_path = tmp / "manifest.json"
        result = self.run_cmd(
            [
                str(SCRIPTS / "fair_packager.py"),
                "--project-name",
                "al-fcc-relax",
                "--engine",
                "VASP",
                "--engine-version",
                "vasp.6.4.2",
                "--inputs",
                str(POSCAR),
                "--outputs",
                str(SKILL_DIR / "evals" / "files" / "OUTCAR"),
                "--units",
                "energy=eV,length=angstrom",
                "--structure-id",
                "mp-134",
                "--out",
                str(manifest_path),
            ]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return manifest_path

    def roundtrip_cmd(self, manifest: Path, target: str, *extra):
        return self.run_cmd(
            [
                str(SCRIPTS / "fair_roundtrip.py"),
                "--manifest",
                str(manifest),
                "--structure",
                str(POSCAR),
                "--target",
                target,
                "--json",
                *extra,
            ]
        )

    def test_export_and_roundtrip_all_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            manifest_path = self.build_manifest(tmp_path)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for target in ("optimade", "nomad", "materials-project"):
                with self.subTest(target=target):
                    result = self.roundtrip_cmd(manifest_path, target)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    payload = json.loads(result.stdout)
                    self.assertIn("inputs", payload)
                    self.assertIn("results", payload)
                    self.assertEqual(payload["inputs"]["target"], target)
                    results = payload["results"]
                    self.assertTrue(results["schema_checks"]["valid"])
                    self.assertEqual(results["schema_checks"]["errors"], [])
                    self.assertTrue(results["roundtrip"]["lossless"])
                    self.assertEqual(results["roundtrip"]["mismatches"], [])
                    self.assertEqual(results["roundtrip"]["restored_manifest"], manifest)

    def test_out_file_then_read_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            manifest_path = self.build_manifest(tmp_path)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for target in ("optimade", "nomad", "materials-project"):
                with self.subTest(target=target):
                    exported_path = tmp_path / f"{target}.json"
                    result = self.roundtrip_cmd(manifest_path, target, "--out", str(exported_path))
                    self.assertEqual(result.returncode, 0, result.stderr)
                    payload = json.loads(result.stdout)
                    exported = json.loads(exported_path.read_text(encoding="utf-8"))
                    self.assertEqual(exported, payload["results"]["exported"])
                    self.assertNotIn("inputs", exported)
                    read_back = self.run_cmd(
                        [
                            str(SCRIPTS / "fair_roundtrip.py"),
                            "--read-back",
                            str(exported_path),
                            "--target",
                            target,
                            "--json",
                        ]
                    )
                    self.assertEqual(read_back.returncode, 0, read_back.stderr)
                    restored = json.loads(read_back.stdout)
                    self.assertEqual(restored["inputs"]["mode"], "read-back")
                    self.assertTrue(restored["results"]["schema_checks"]["valid"])
                    self.assertEqual(restored["results"]["restored_manifest"], manifest)

    def test_accepts_fair_packager_json_envelope(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            envelope_path = tmp_path / "envelope.json"
            result = self.run_cmd(
                [
                    str(SCRIPTS / "fair_packager.py"),
                    "--project-name",
                    "al-fcc-relax",
                    "--engine",
                    "VASP",
                    "--engine-version",
                    "vasp.6.4.2",
                    "--inputs",
                    str(POSCAR),
                    "--outputs",
                    str(SKILL_DIR / "evals" / "files" / "OUTCAR"),
                    "--units",
                    "energy=eV",
                    "--structure-id",
                    "mp-134",
                    "--json",
                ]
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            envelope_path.write_text(result.stdout, encoding="utf-8")
            roundtrip = self.roundtrip_cmd(envelope_path, "optimade")
            self.assertEqual(roundtrip.returncode, 0, roundtrip.stderr)
            payload = json.loads(roundtrip.stdout)
            self.assertTrue(payload["results"]["roundtrip"]["lossless"])

    def test_human_readable_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest_path = self.build_manifest(Path(tmp))
            result = self.run_cmd(
                [
                    str(SCRIPTS / "fair_roundtrip.py"),
                    "--manifest",
                    str(manifest_path),
                    "--structure",
                    str(POSCAR),
                    "--target",
                    "nomad",
                ]
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("schema valid=True", result.stdout)
            self.assertIn("round-trip lossless", result.stdout)

    def test_validation_errors_exit_2_with_json_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            manifest_path = self.build_manifest(tmp_path)

            # Missing --structure is a validation error (exit 2).
            missing_structure = self.run_cmd(
                [
                    str(SCRIPTS / "fair_roundtrip.py"),
                    "--manifest",
                    str(manifest_path),
                    "--target",
                    "optimade",
                    "--json",
                ]
            )
            self.assertEqual(missing_structure.returncode, 2)
            self.assertIn("error", json.loads(missing_structure.stdout))
            self.assertIn("--structure", json.loads(missing_structure.stdout)["error"])

            # Missing manifest file is a validation error (exit 2).
            missing_manifest = self.roundtrip_cmd(tmp_path / "absent.json", "nomad")
            self.assertEqual(missing_manifest.returncode, 2)
            self.assertIn("error", json.loads(missing_manifest.stdout))

            # Malformed manifest content is a validation error (exit 2).
            bad_manifest = tmp_path / "bad_manifest.json"
            bad_manifest.write_text('{"project_name": "only"}', encoding="utf-8")
            bad_result = self.roundtrip_cmd(bad_manifest, "materials-project")
            self.assertEqual(bad_result.returncode, 2)
            self.assertIn("invalid fair manifest", json.loads(bad_result.stdout)["error"])

            # --out is rejected in read-back mode.
            exported_path = tmp_path / "exported.json"
            export = self.roundtrip_cmd(manifest_path, "optimade", "--out", str(exported_path))
            self.assertEqual(export.returncode, 0, export.stderr)
            bad_read_back = self.run_cmd(
                [
                    str(SCRIPTS / "fair_roundtrip.py"),
                    "--read-back",
                    str(exported_path),
                    "--target",
                    "optimade",
                    "--out",
                    str(tmp_path / "nope.json"),
                    "--json",
                ]
            )
            self.assertEqual(bad_read_back.returncode, 2)
            self.assertIn("--out", json.loads(bad_read_back.stdout)["error"])

    def test_tampered_export_fails_read_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            manifest_path = self.build_manifest(tmp_path)
            exported_path = tmp_path / "exported.json"
            export = self.roundtrip_cmd(manifest_path, "materials-project", "--out", str(exported_path))
            self.assertEqual(export.returncode, 0, export.stderr)
            doc = json.loads(exported_path.read_text(encoding="utf-8"))
            doc["composition"]["Al"] = 3.0
            tampered_path = tmp_path / "tampered.json"
            tampered_path.write_text(json.dumps(doc), encoding="utf-8")
            result = self.run_cmd(
                [
                    str(SCRIPTS / "fair_roundtrip.py"),
                    "--read-back",
                    str(tampered_path),
                    "--target",
                    "materials-project",
                    "--json",
                ]
            )
            self.assertEqual(result.returncode, 2)
            error = json.loads(result.stdout)["error"]
            self.assertIn("invalid materials-project document", error)
            self.assertIn("composition counts must sum to nsites", error)


    def test_json_envelope_carries_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            manifest_path = self.build_manifest(tmp_path)
            for target in ("optimade", "nomad", "materials-project"):
                with self.subTest(target=target):
                    result = self.roundtrip_cmd(manifest_path, target)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    payload = json.loads(result.stdout)
                    self.assertIn("notes", payload)
                    self.assertIsInstance(payload["notes"], list)
                    self.assertTrue(payload["notes"])
                    exported_path = tmp_path / f"{target}.json"
                    self.roundtrip_cmd(manifest_path, target, "--out", str(exported_path))
                    read_back = self.run_cmd(
                        [
                            str(SCRIPTS / "fair_roundtrip.py"),
                            "--read-back",
                            str(exported_path),
                            "--target",
                            target,
                            "--json",
                        ]
                    )
                    self.assertEqual(read_back.returncode, 0, read_back.stderr)
                    notes = json.loads(read_back.stdout)["notes"]
                    self.assertTrue(any("read-back" in note for note in notes), notes)

    def test_validation_error_exits_2_with_a_stderr_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "broken.json"
            broken.write_text('{"data": {}}', encoding="utf-8")
            result = self.run_cmd(
                [
                    str(SCRIPTS / "fair_roundtrip.py"),
                    "--read-back",
                    str(broken),
                    "--target",
                    "optimade",
                    "--json",
                ]
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("Error:", result.stderr)
            self.assertIn("error", json.loads(result.stdout))

    def test_oversized_document_is_refused_before_it_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            big = Path(tmp) / "big.json"
            big.write_bytes(b" " * (5 * 1024 * 1024 + 1))
            result = self.run_cmd(
                [
                    str(SCRIPTS / "fair_roundtrip.py"),
                    "--read-back",
                    str(big),
                    "--target",
                    "optimade",
                    "--json",
                ]
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("exceeds size limit", result.stderr)


if __name__ == "__main__":
    unittest.main()
