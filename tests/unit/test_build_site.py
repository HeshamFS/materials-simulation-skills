"""The website generator and the live stability check on the website."""

import json
import shutil
import subprocess
from pathlib import Path
from unittest import TestCase, main, mock, skipUnless

from tests.unit._utils import load_module

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"


class TestBuildSite(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_module("build_site", "tools/build_site.py")
        cls.index = json.loads((ROOT / "skills_index.json").read_text(encoding="utf-8"))
        cls.config = json.loads((SITE / "config.json").read_text(encoding="utf-8"))

    def build(self, **changes):
        config = {**self.config, **changes}
        with mock.patch.object(self.tool, "examples", return_value=[]), \
                mock.patch.object(self.tool.json, "loads", side_effect=[self.index, config]):
            text = self.tool.build()
        return json.loads(text.split("window.SITE = ", 1)[1].rstrip().rstrip(";"))

    def test_every_skill_is_on_the_site(self):
        data = self.build()
        self.assertEqual({s["id"] for s in data["skills"]}, {s["name"] for s in self.index["skills"]})
        self.assertTrue(all(s["summary"] and s["scripts"] for s in data["skills"]))

    def test_hidden_skill_is_left_out_everywhere(self):
        data = self.build(hidden=["ontology-explorer"])
        self.assertNotIn("ontology-explorer", json.dumps(data))

    def test_unlisted_category_still_shows(self):
        data = self.build(categories=[])
        self.assertEqual({c["id"] for c in data["categories"]}, {s["category"] for s in self.index["skills"]})

    def test_config_and_pictures_name_real_skills(self):
        names = {s["name"] for s in self.index["skills"]}
        art = (SITE / "art.js").read_text(encoding="utf-8")
        pictures = json.loads(art.split("window.ART = ", 1)[1].rstrip().rstrip(";"))
        self.assertLessEqual(set(pictures), names)
        self.assertLessEqual(set(self.config["blurbs"]), names)
        self.assertEqual(len(set(pictures.values())), len(pictures))

    def test_readme_shows_every_skill(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for skill in self.index["skills"]:
            with self.subTest(skill=skill["name"]):
                self.assertIn(f"#skill-{skill['name']}\"", readme)
                self.assertIn(f"/readme/{skill['name']}.svg\"", readme)


@skipUnless(shutil.which("node"), "needs Node.js")
class TestLiveCheck(TestCase):
    def test_website_verdict_matches_cfl_checker(self):
        cfl = load_module("cfl_checker_site", "skills/core-numerical/numerical-stability/scripts/cfl_checker.py")
        cases = [{"dx": dx, "dt": dt, "v": v} for dx in (0.005, 0.01, 0.02)
                 for dt in (0.001, 0.0025, 0.005, 0.006, 0.01) for v in (0.5, 1.0, 2.0, 3.5)]
        code = "const c=require(process.argv[1]);console.log(JSON.stringify(JSON.parse(process.argv[2]).map(c.verdict)))"
        out = subprocess.run(["node", "-e", code, str(SITE / "check.js"), json.dumps(cases)],
                             capture_output=True, text=True, check=True).stdout
        for case, got in zip(cases, json.loads(out)):
            want = cfl.compute_cfl(case["dx"], case["dt"], case["v"], None, None, 1, "explicit", None, None, None, 1.0)
            with self.subTest(**case):
                self.assertEqual(got["stable"], want["stable"])
                self.assertAlmostEqual(got["cfl"], want["metrics"]["cfl"], places=12)
                self.assertAlmostEqual(got["recommended"], want["recommended_dt"], places=12)


if __name__ == "__main__":
    main()
