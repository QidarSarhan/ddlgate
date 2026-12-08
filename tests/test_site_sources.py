"""Source contract tests; run with Python after regenerating adapters."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build


class SiteSourcesTest(unittest.TestCase):
    def test_cursor_generation_preserves_unverified_status(self):
        src = build.load_sources(ROOT)
        vendor = next(v for v in build.VENDORS if v["dir"] == "cursor")
        self.assertEqual(vendor["status"], "docs")
        text = build._vendor_install_md(src, vendor)
        self.assertIn("# DDLGate with Cursor", text)
        self.assertIn("1. Copy `ddlgate` to `.cursor/skills/ddlgate`", text)
        self.assertIn("live install not yet verified in a live agent session", text)
        self.assertIn("have not been verified", text)
        self.assertNotIn("tested locally", text)
        files = build.gen_vendors(src)
        self.assertEqual(files["vendors/cursor/INSTALL.md"].decode("utf-8"), text)
        self.assertIn("vendors/cursor/ddlgate/SKILL.md", files)
        for lang in ("en", "ar"):
            row = next(line for line in build.gen_install_block(src, lang).splitlines()
                       if line.startswith("| Cursor |"))
            self.assertIn(".cursor/skills/ddlgate/", row)
            self.assertIn("live install not yet verified in a live agent session", row)

    def test_site_metadata_and_sources(self):
        with open(os.path.join(ROOT, "product.json"), encoding="utf-8") as fh:
            product = json.load(fh)
        self.assertRegex(product["repo"], r"^(<owner>|[A-Za-z0-9-]+)/ddlgate$")
        site = product["site"]
        for lang in ("en", "ar"):
            for key in ("language", "install", "evidence", "limits", "security", "demo", "endorsement"):
                self.assertTrue(site[lang][key].strip(), (lang, key))
            self.assertIn("OmniMesh", site[lang]["endorsement"])
        self.assertEqual(site["en"]["language"], "العربية")
        self.assertEqual(site["ar"]["language"], "English")
        self.assertTrue(site["evidence"])
        for rel in site["evidence"] + [site["security_source"]]:
            self.assertFalse(os.path.isabs(rel))
            self.assertNotIn("..", rel.split("/"))
            with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
                self.assertTrue(fh.read().strip())
        self.assertEqual(site["security_source"], "SECURITY.md")
        self.assertEqual(site["allowed_external_urls"], [
            "https://github.com/" + product["repo"],
            "https://laravel.com/docs/12.x/migrations",
        ])

    def test_skill_external_links_are_allowlisted(self):
        import re
        with open(os.path.join(ROOT, "product.json"), encoding="utf-8") as fh:
            allowed = json.load(fh)["site"]["allowed_external_urls"]
        with open(os.path.join(ROOT, "skills", "ddlgate", "SKILL.md"), encoding="utf-8") as fh:
            links = re.findall(r"\]\((https://[^)]+)\)", fh.read())
        self.assertIn("https://laravel.com/docs/12.x/migrations", links)
        for link in links:
            self.assertIn(link, allowed)


if __name__ == "__main__":
    unittest.main()
