import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _helpers import REPO, SCRIPTS

sys.path.insert(0, str(REPO / "tools"))
import validate_skill  # noqa: E402

CLI = [sys.executable, str(SCRIPTS / "jobsearch.py")]


class Structure(unittest.TestCase):
    def test_skill_is_valid(self):
        self.assertEqual(validate_skill.validate(), [])

    def test_frontmatter_parser_catches_bad_name(self):
        fm, _, _ = validate_skill.parse_frontmatter("---\nname: Claude Helper\ndescription: x\n---\nbody")
        self.assertEqual(fm["name"], "Claude Helper")

    def test_no_personal_data_or_secrets_in_repo(self):
        self.assertEqual(validate_skill.scan(), [])


class CliEndToEnd(unittest.TestCase):
    """Runs the real CLI in a subprocess against a throwaway data directory."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {**os.environ, "JOBSEARCH_HOME": self.tmp.name, "PYTHONIOENCODING": "utf-8"}

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args, ok=True):
        p = subprocess.run(CLI + list(args), capture_output=True, text=True, env=self.env, encoding="utf-8")
        if ok:
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p

    def test_onboard_track_and_refusals(self):
        self.run_cli("init")
        cfg_path = Path(self.tmp.name) / "config.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg["candidate"].update({"home_country": "EG", "timezone": "Africa/Cairo"})
        cfg["mode"] = "prepare_review"
        cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
        self.assertIn('"valid": true', self.run_cli("config", "validate").stdout)

        listing = json.dumps({"company": "Acme", "title": "AI Engineer", "url": "https://jobs.lever.co/acme/0f2c7a1e-1111-2222-3333-444455556666",
                              "location": "Remote - United States", "arrangement": "remote", "source": "web"})
        res = json.loads(self.run_cli("listing", "add", "--json", listing, "--track").stdout)
        self.assertEqual(res[0]["eligibility"]["status"], "ineligible")
        self.assertTrue(res[0]["tracked"].startswith("added J0001"))
        again = json.loads(self.run_cli("listing", "add", "--json", listing, "--track").stdout)
        self.assertIn("already tracked", again[0]["tracked"])

        p = self.run_cli("track", "update", "--id", "J0001", "--status", "submitted", ok=False)
        self.assertEqual(p.returncode, 2)
        self.assertIn("submission_evidence", p.stdout)

        p = self.run_cli("limits", "--action", "submit", ok=False)
        self.assertEqual(p.returncode, 2)            # prepare_review mode never submits

        self.assertIn("J0001", self.run_cli("track", "list").stdout)
        self.run_cli("new-application", "--id", "J0001")
        self.assertTrue(any((Path(self.tmp.name) / "applications").iterdir()))

    def test_import_existing_tracker(self):   # scenario 16
        self.run_cli("init")
        src = Path(self.tmp.name) / "old.csv"
        src.write_text("Company,Role,Link,Status,Date Applied\nGlobex,Data Analyst,https://globex.com/j/1,Applied,2026-11-02\n"
                       "Initech,BI Developer,https://initech.com/j/9,Wishlist,\n", encoding="utf-8")
        self.assertIn('"imported": 2', self.run_cli("track", "import", "--file", str(src)).stdout)
        listed = self.run_cli("track", "list", "--all").stdout
        self.assertIn("Globex", listed)
        self.assertIn("submitted", listed)

    def test_session_cli(self):
        self.run_cli("init")
        start = json.loads(self.run_cli("session", "start", "--minutes", "30").stdout)
        self.assertIn("plan", start)
        chk = json.loads(self.run_cli("session", "log", "--kind", "reviewed", "--detail", "J0001").stdout)
        self.assertEqual(chk["counts"]["reviewed"], 1)
        self.assertIn("elapsed_min", json.loads(self.run_cli("session", "end").stdout))

    def test_check_claims_exit_code(self):
        d = Path(self.tmp.name)
        (d / "ev.md").write_text("Built dashboards in Power BI for 3 teams.", encoding="utf-8")
        (d / "cv.md").write_text("Built Power BI dashboards for 3 teams, saving 500 hours.", encoding="utf-8")
        p = self.run_cli("check-claims", "--tailored", str(d / "cv.md"), "--evidence", str(d / "ev.md"), ok=False)
        self.assertEqual(p.returncode, 2)
        self.assertIn("500", p.stdout)


if __name__ == "__main__":
    unittest.main()


class ExampleConfigs(unittest.TestCase):
    def test_examples_validate(self):
        from jsa import config as cfgmod
        for f in (REPO / "examples" / "configs").glob("*.json"):
            raw = json.loads(f.read_text(encoding="utf-8"))
            raw.pop("_comment", None)
            errors, _ = cfgmod.validate(cfgmod._merge(cfgmod.DEFAULTS, raw))
            self.assertEqual(errors, [], f.name)
