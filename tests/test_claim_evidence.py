"""Check the documented version advice and CI targets against local sources."""
import json
import re
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "ddlgate" / "scripts"))
import ddlgate


class ClaimEvidence(unittest.TestCase):
    def setUp(self):
        self.product = json.loads((ROOT / "product.json").read_text(encoding="utf-8"))

    def test_laravel_threshold_has_sources_and_matches_advice(self):
        claim = next(s for s in self.product["limits"] if "->online() threshold" in s)
        self.assertIn("12.23", claim)
        self.assertIn("--laravel-version 12.23", claim)
        for rel in ("skills/ddlgate/scripts/ddlgate.py",
                    "tests/test_ddlgate.py",
                    "skills/ddlgate/references/patterns.md"):
            self.assertIn(rel, claim)
            self.assertTrue((ROOT / rel).is_file())
        patterns = (ROOT / "skills/ddlgate/references/patterns.md").read_text(encoding="utf-8")
        self.assertIn("Laravel 12.23 and later", patterns)
        self.assertIn("->online()", patterns)
        self.assertIn("no ->online()", ddlgate.online_hint(SimpleNamespace(laravel=(12, 22))))
        self.assertIn("Add ->online()", ddlgate.online_hint(SimpleNamespace(laravel=(12, 23))))

    def test_python_versions_match_ci_targets(self):
        claim = next(s for s in self.product["limits"] if "CI targets" in s)
        rel = "skills/ddlgate/references/limits.md"
        self.assertIn(rel, claim)
        source = (ROOT / rel).read_text(encoding="utf-8")
        for text in ("Python 3.8, 3.10 and 3.13 on Ubuntu and Windows", "3.10 and 3.13 on macOS"):
            self.assertIn(text, claim)
            self.assertIn(text, source)
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn('python: ["3.8", "3.10", "3.13"]', workflow)
        self.assertIn("os: [ubuntu-latest, windows-latest]", workflow)
        for version in ("3.10", "3.13"):
            self.assertRegex(workflow, r'macos-latest\s+python: "' + re.escape(version) + '"')
        self.assertIn("check discovery in your client", claim)
        self.assertIn("request the README demo", source)


if __name__ == "__main__":
    unittest.main()
