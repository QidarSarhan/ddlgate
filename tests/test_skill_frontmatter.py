"""Frontmatter descriptions must be valid YAML plain scalars (no ': ' or ' #' unless quoted)."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _description(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            return None
        if line.startswith("description:"):
            return line[len("description:"):].strip()
    return None


class SkillFrontmatterYaml(unittest.TestCase):
    def test_source_description_has_arabic_triggers_and_safe_length(self):
        value = _description(ROOT / "skills" / "ddlgate" / "SKILL.md")
        self.assertIsNotNone(value)
        self.assertRegex(value, r"[\u0621-\u064a]")
        self.assertNotIn(": ", value)
        self.assertNotIn(" #", value)
        self.assertFalse(value.endswith(":"))
        self.assertLessEqual(len(value), 1024)
        self.assertLessEqual(len(value), 700)

    def test_unquoted_descriptions_are_valid_plain_scalars(self):
        checked = 0
        for path in ROOT.rglob("SKILL.md"):
            if "_to_delete" in path.parts:
                continue
            value = _description(path)
            if value is None:
                continue
            checked += 1
            if value[:1] in ("'", '"', ">", "|"):
                continue
            self.assertNotIn(": ", value, str(path))
            self.assertNotIn(" #", value, str(path))
            self.assertFalse(value.endswith(":"), str(path))
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
