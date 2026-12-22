"""Tests for the Materials Simulation Skill Protocol conformance checks.

Guards (a) that every skill in the repo conforms (so the protocol gates can't
silently regress), and (b) that the new validator rules — spec name format and
standardized Security subsections — actually accept valid input and reject the
specific violations they target.
"""
import re
import unittest

from materials_simulation_skills.skill_utils import (
    SECURITY_SUBSECTIONS,
    SPEC_NAME_RE,
    find_repo_root,
    validate_skills,
)


class TestAllSkillsConform(unittest.TestCase):
    def test_repo_passes_validation(self):
        result = validate_skills(find_repo_root())
        self.assertTrue(result["ok"], msg=f"protocol violations: {result['errors']}")
        self.assertEqual(result["errors"], [])

    def test_every_skill_has_standardized_security_subsections(self):
        root = find_repo_root()
        from materials_simulation_skills.skill_utils import iter_skill_dirs
        for skill_dir in iter_skill_dirs(root):
            content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
            for sub in SECURITY_SUBSECTIONS:
                self.assertRegex(
                    content, rf"(?m)^#{{2,4}}\s+{re.escape(sub)}\b",
                    msg=f"{skill_dir.name} missing Security subsection '{sub}'",
                )


class TestSpecNameRule(unittest.TestCase):
    def _valid(self, name):
        return bool(SPEC_NAME_RE.match(name)) and "--" not in name

    def test_accepts_valid_names(self):
        for name in ("numerical-stability", "skill-evaluator", "a", "abc123", "x" * 64):
            self.assertTrue(self._valid(name), msg=name)

    def test_rejects_invalid_names(self):
        for name in (
            "PDF-Processing",      # uppercase
            "-leading",            # leading hyphen
            "trailing-",           # trailing hyphen
            "double--hyphen",      # consecutive hyphens
            "x" * 65,              # too long
            "has space",           # space
            "under_score",         # underscore not allowed
        ):
            self.assertFalse(self._valid(name), msg=name)


class TestValidatorCatchesViolations(unittest.TestCase):
    """The validator must flag broken Security sections, missing Bash, and tier mismatches."""

    def _make_fake_repo(self, tmp: str, skill_md: str, with_script: bool = True):
        from pathlib import Path
        root = Path(tmp)
        (root / "pyproject.toml").write_text("[project]\nname='tmp'\n", encoding="utf-8")
        sdir = root / "skills" / "test-cat" / "demo-skill"
        (sdir / "scripts").mkdir(parents=True)
        (sdir / "evals").mkdir(parents=True)
        (sdir / "SKILL.md").write_text(skill_md, encoding="utf-8")
        (sdir / "CHANGELOG.md").write_text("# Changelog\n## 1.0.0\n", encoding="utf-8")
        (sdir / "evals" / "evals.json").write_text(
            '{"evals":[{"id":1,"assertions":["a"]},{"id":2,"assertions":["b"]},{"id":3,"assertions":["c"]}]}',
            encoding="utf-8",
        )
        if with_script:
            (sdir / "scripts" / "demo.py").write_text(
                "import argparse\nif __name__ == '__main__':\n    p = argparse.ArgumentParser(); p.add_argument('--json')\n",
                encoding="utf-8",
            )
        return root

    def test_missing_subsection_is_an_error(self):
        import tempfile
        skill_md = (
            "---\nname: demo-skill\ndescription: Demo.\nallowed-tools: Read, Bash\n"
            "metadata:\n  security_tier: high\n  standards:\n    - Standard A\n---\n"
            "## Verification checklist\n## Common pitfalls\n## Security\n### Input Validation\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_fake_repo(tmp, skill_md)
            result = validate_skills(root, skill_name="demo-skill")
            self.assertFalse(result["ok"])
            self.assertTrue(any("File Access" in e for e in result["errors"]))

    def test_script_bearing_skill_without_bash_is_rejected(self):
        import tempfile
        skill_md = (
            "---\nname: demo-skill\ndescription: Demo.\nallowed-tools: Read, Write\n"
            "metadata:\n  security_tier: medium\n  standards:\n    - Standard A\n---\n"
            "## Verification checklist\n## Common pitfalls\n## Security\n"
            "### Input Validation\n### File Access\n### Tool Restrictions\n### Safety Measures\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_fake_repo(tmp, skill_md, with_script=True)
            result = validate_skills(root, skill_name="demo-skill")
            self.assertFalse(result["ok"])
            self.assertTrue(any("does not include 'Bash'" in e for e in result["errors"]))

    def test_security_tier_mismatch_is_rejected(self):
        import tempfile
        skill_md = (
            "---\nname: demo-skill\ndescription: Demo.\nallowed-tools:\n  - Bash\n  - Read\n"
            "metadata:\n  security_tier: low\n  standards:\n    - Standard A\n---\n"
            "## Verification checklist\n## Common pitfalls\n## Security\n"
            "### Input Validation\n### File Access\n### Tool Restrictions\n### Safety Measures\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_fake_repo(tmp, skill_md, with_script=True)
            result = validate_skills(root, skill_name="demo-skill")
            self.assertFalse(result["ok"])
            self.assertTrue(any("does not match allowed-tools" in e for e in result["errors"]))

    def test_block_style_allowed_tools_parses(self):
        from materials_simulation_skills.skill_utils import frontmatter_allowed_tools
        sdir = find_repo_root() / "skills" / "core-numerical" / "convergence-study"
        self.assertEqual(frontmatter_allowed_tools(sdir), ["Bash", "Read"])

    def test_unknown_and_self_depends_on_are_rejected(self):
        import tempfile
        for dep in ("nonexistent-skill", "demo-skill"):
            skill_md = (
                "---\nname: demo-skill\ndescription: Demo.\nallowed-tools: Read, Bash\n"
                f"metadata:\n  security_tier: high\n  standards:\n    - Standard A\n  depends_on:\n    - {dep}\n---\n"
                "## Verification checklist\n## Common pitfalls\n## Security\n"
                "### Input Validation\n### File Access\n### Tool Restrictions\n### Safety Measures\n"
            )
            with tempfile.TemporaryDirectory() as tmp:
                root = self._make_fake_repo(tmp, skill_md, with_script=True)
                result = validate_skills(root, skill_name="demo-skill")
                self.assertFalse(result["ok"], msg=f"expected failure for depends_on={dep}")
                self.assertTrue(any("depends_on" in e for e in result["errors"]))


if __name__ == "__main__":
    unittest.main()
