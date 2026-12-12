"""Guard review claims against local sources; these checks do not certify past runs."""
import json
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

    def test_python_versions_are_attributed_historical_evidence(self):
        claim = next(s for s in self.product["limits"] if "historical evidence" in s)
        rel = "skills/ddlgate/references/limits.md"
        self.assertIn(rel, claim)
        source = (ROOT / rel).read_text(encoding="utf-8")
        for text in ("3.11, 3.12 and 3.13", "Python 3.8, Windows and macOS"):
            self.assertIn(text, claim)
            self.assertIn(text, source)
        self.assertIn("not a fresh verification", claim)
        self.assertIn("check discovery in your client", claim)
        self.assertIn("request the README demo", source)


if __name__ == "__main__":
    unittest.main()
