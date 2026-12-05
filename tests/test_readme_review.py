"""Regression coverage for DDLGate README review fixes."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build


class ReadmeReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = build.load_sources(ROOT)
        cls.pages = {}
        for lang in ("en", "ar"):
            with open(os.path.join(ROOT, "docs", "README.%s.md.in" % lang), encoding="utf-8") as source:
                cls.pages[lang] = build.render_readme(cls.src, source.read(), lang)

    def test_all_limits_and_foreign_key_note_are_consolidated(self):
        en, ar = self.pages["en"], self.pages["ar"]
        section = en.split("## Limits\n", 1)[1].split("\n## ", 1)[0]
        for limit in self.src["product"]["limits"]:
            self.assertIn(limit, section)
        self.assertIn("A foreign key", section)
        section = ar.split("## الحدود\n", 1)[1].split("\n## ", 1)[0]
        for phrase in ("حجم الجدول أو كثافة استخدامه", "القواعد المعتمدة على الحجم",
                       "لا يثبت انعدام توقف الخدمة", "لا تُنفَّذ الترحيلات",
                       "لا تُقاس الأقفال الفعلية", "بيانات بحجم بيانات الإنتاج",
                       "الجداول الديناميكية", "PostgreSQL 18", "المفتاح الأجنبي"):
            self.assertIn(phrase, section)

    def test_comparison_is_documentation_only_with_no_execution_claim(self):
        self.assertIn("documentation-only comparison", self.pages["en"])
        self.assertIn("Competitors were not run", self.pages["en"])
        self.assertIn("مستندة إلى الوثائق فقط", self.pages["ar"])
        self.assertIn("لم تُشغَّل الأدوات المنافسة", self.pages["ar"])
        self.assertNotIn("2026-11", self.pages["en"])
        self.assertNotIn("نوفمبر 2026", self.pages["ar"])

    def test_tool_guidance_links_evidence_and_qualifies_verification(self):
        for page in self.pages.values():
            for path in ("vendors/README.md", "CHANGELOG.md", "skills/ddlgate/references/limits.md"):
                self.assertIn("](%s)" % path, page)
            self.assertNotIn("Tested locally", page)
            self.assertNotIn("اختُبرت محليًا", page)
        self.assertIn("install and discovery unverified", self.pages["en"])
        self.assertIn("لم يُتحقق من التثبيت", self.pages["ar"])

    def test_arabic_install_lead_in_direction_and_command_parity(self):
        ar = build.gen_install_block(self.src, "ar")
        en = build.gen_install_block(self.src, "en")
        self.assertIn("لكل أداة مجلد جاهز للنسخ", ar)
        self.assertIn('<div dir="ltr">\n\n| Tool | Install |', ar)
        self.assertEqual(ar.count('<div dir="ltr">'), ar.count("</div>"))
        self.assertEqual(re.findall(r"`([^`]+)`", en), re.findall(r"`([^`]+)`", ar))

    def test_navigation_and_glosses(self):
        self.assertIn("[المساهمة](CONTRIBUTING.md)", self.pages["ar"])
        self.assertIn("بلاغًا (issue)", self.pages["ar"])
        self.assertIn("دوال رد النداء (callback)", self.pages["ar"])

    def test_section_and_command_parity(self):
        self.assertEqual(len(re.findall(r"^#{2,3} ", self.pages["en"], re.M)),
                         len(re.findall(r"^#{2,3} ", self.pages["ar"], re.M)))
        for command in ("python3 -I skills/ddlgate/scripts/ddlgate.py check examples/unsafe/2026_01_02_000001_raw_index.php --pg-version 15",
                        "python3 -I skills/ddlgate/scripts/ddlgate.py check database/migrations --config ddlgate.json"):
            for page in self.pages.values():
                self.assertIn(command, page)

    def test_generated_reads_templates(self):
        expected = build.generated(self.src)
        self.assertEqual(expected["README.md"].decode("utf-8"), self.pages["en"])
        self.assertEqual(expected["README.ar.md"].decode("utf-8"), self.pages["ar"])


if __name__ == "__main__":
    unittest.main()
