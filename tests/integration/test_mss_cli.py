import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class TestMssCli(unittest.TestCase):
    def run_mss(self, args):
        return subprocess.run(
            [sys.executable, "-m", "materials_simulation_skills.cli", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_list_json_contains_new_skill(self):
        result = self.run_mss(["list", "--json"])
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        names = {item["name"] for item in payload}
        self.assertIn("simulation-failure-triage", names)
        self.assertIn("fair-simulation-packager", names)

    def test_validate_single_skill_json(self):
        result = self.run_mss(["validate", "--skill", "md-analysis-planner", "--json"])
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["ok"], payload["errors"])

    def test_run_existing_skill_script(self):
        result = self.run_mss(
            [
                "run",
                "numerical-stability",
                "cfl_checker",
                "--",
                "--dx",
                "0.1",
                "--dt",
                "0.01",
                "--velocity",
                "1.0",
                "--json",
            ]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertIn("stable", payload)

    def test_install_to_temp_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_mss(
                [
                    "install",
                    "--agent",
                    "codex",
                    "--scope",
                    "user",
                    "--skill",
                    "md-analysis-planner",
                    "--dest",
                    tmp,
                    "--json",
                ]
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            installed = Path(tmp) / "md-analysis-planner" / "SKILL.md"
            self.assertTrue(installed.exists())

    def test_validate_unknown_skill_fails(self):
        result = self.run_mss(["validate", "--skill", "not-a-skill"])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unknown skill", result.stderr)

    def test_run_uses_caller_cwd_for_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "sim_cfg.json"
            cfg.write_text(json.dumps({"dt": 0.001, "dx": 0.01, "steps": 10}), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "materials_simulation_skills.cli",
                    "run",
                    "simulation-validator",
                    "preflight_checker",
                    "--",
                    "--config",
                    "sim_cfg.json",
                    "--json",
                ],
                cwd=tmp,
                env={"PYTHONPATH": str(ROOT), **__import__("os").environ},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["inputs"]["config"], "sim_cfg.json")
            self.assertIn("status", payload["report"])

    def test_run_rejects_script_path_traversal(self):
        for bad_script in ("../SKILL.md", "..\\SKILL.md", "/etc/passwd", "sub/script.py"):
            result = self.run_mss(["run", "numerical-stability", bad_script])
            self.assertEqual(result.returncode, 2, f"expected exit 2 for {bad_script}")

    def test_install_project_scope_uses_caller_cwd_and_excludes_caches(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "materials_simulation_skills.cli",
                    "install",
                    "--agent",
                    "codex",
                    "--scope",
                    "project",
                    "--skill",
                    "md-analysis-planner",
                    "--json",
                ],
                cwd=tmp,
                env={"PYTHONPATH": str(ROOT), **__import__("os").environ},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            installed_dir = Path(tmp) / ".agents" / "skills" / "md-analysis-planner"
            self.assertTrue((installed_dir / "SKILL.md").is_file())
            self.assertEqual(list(installed_dir.rglob("__pycache__")), [])
            self.assertEqual(list(installed_dir.rglob("*.pyc")), [])

    def test_commands_ignore_a_foreign_project_with_a_skills_folder(self):
        """list/run in another project must serve the bundled skills, not its skills/ folder."""
        with tempfile.TemporaryDirectory() as tmp:
            mine = Path(tmp) / "skills" / "mine"
            mine.mkdir(parents=True)
            (Path(tmp) / "pyproject.toml").write_text('[project]\nname = "other"\n', encoding="utf-8")
            (mine / "SKILL.md").write_text("---\nname: mine\ndescription: x\n---\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "materials_simulation_skills.cli", "list"],
                cwd=tmp,
                env={"PYTHONPATH": str(ROOT), **__import__("os").environ},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("numerical-stability", result.stdout)
            self.assertNotIn("mine", result.stdout)

    def test_force_install_never_deletes_the_skill_source(self):
        source = ROOT / "skills" / "core-numerical"
        result = self.run_mss(
            ["install", "--agent", "codex", "--skill", "time-stepping", "--dest", str(source), "--force"]
        )
        self.assertEqual(result.returncode, 2)
        self.assertTrue((source / "time-stepping" / "SKILL.md").is_file())

    def test_conflict_leaves_no_partial_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "workflow-engine-mapper").mkdir()
            result = self.run_mss(["install", "--agent", "codex", "--all", "--dest", tmp])
            self.assertEqual(result.returncode, 2)
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["workflow-engine-mapper"])

    def test_install_rejects_mutually_exclusive_targets(self):
        result = self.run_mss(
            ["install", "--agent", "codex", "--skill", "md-analysis-planner", "--all"]
        )
        self.assertEqual(result.returncode, 2)

    def test_install_resolves_depends_on_and_runs_standalone(self):
        """Installing ontology-mapper must also install ontology-explorer so scripts work."""
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_mss(
                [
                    "install",
                    "--agent",
                    "codex",
                    "--scope",
                    "user",
                    "--skill",
                    "ontology-mapper",
                    "--dest",
                    tmp,
                    "--json",
                ]
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            installed_names = [Path(p).name for p in payload["installed"]]
            self.assertIn("ontology-explorer", installed_names)
            self.assertIn("ontology-mapper", installed_names)
            # Verify the installed ontology-mapper script actually works standalone.
            mapper_script = Path(tmp) / "ontology-mapper" / "scripts" / "concept_mapper.py"
            proc = subprocess.run(
                [sys.executable, str(mapper_script), "--ontology", "cmso", "--term", "unit cell", "--json"],
                cwd=tmp,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertTrue(out["results"]["matches"])
            # Installing a second dependent (ontology-validator) must not fail on already-installed dep.
            result2 = self.run_mss(
                [
                    "install",
                    "--agent",
                    "codex",
                    "--scope",
                    "user",
                    "--skill",
                    "ontology-validator",
                    "--dest",
                    tmp,
                    "--json",
                ]
            )
            self.assertEqual(result2.returncode, 0, result2.stderr)
            self.assertTrue((Path(tmp) / "ontology-validator" / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
