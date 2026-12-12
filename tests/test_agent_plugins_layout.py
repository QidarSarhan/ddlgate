import re
"""Agent Plugins 1.0.0 layout regression checks (standard library only)."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import build


class AgentPluginsLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace = tempfile.TemporaryDirectory()
        cls.root = Path(cls.workspace.name) / "product"
        shutil.copytree(REPO, cls.root, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "*.pyc", "dist"))
        cls.command = [sys.executable, "-I", str(cls.root / "tools/build.py")]
        result = subprocess.run(cls.command, capture_output=True, text=True)
        if result.returncode:
            cls.workspace.cleanup()
            raise AssertionError(result.stdout + result.stderr)
        cls.src = build.load_sources(str(cls.root))
        cls.manifest = json.loads((cls.root / "plugin.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.workspace.cleanup()

    def test_apm_root_manifest_exists_after_build(self):
        self.assertTrue((self.root / "plugin.json").is_file())

    def test_apm_closed_top_level_and_deterministic_key_order(self):
        allowed = {"$schema", "name", "version", "description", "author", "homepage",
                   "repository", "license", "keywords", "extensions"}
        self.assertLessEqual(set(self.manifest), allowed)
        self.assertEqual(list(self.manifest),
                         ["$schema", "name", "version", "description", "license", "keywords"]
                         + (["repository"] if "repository" in self.manifest else []))

    def test_apm_schema_uri_is_exact(self):
        self.assertEqual(self.manifest["$schema"],
                         "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json")

    def test_apm_name_matches_skill_directory_rules(self):
        name = self.manifest["name"]
        self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(name), 64)
        product = json.loads((self.root / "product.json").read_text(encoding="utf-8"))
        self.assertEqual(name, product["name"])
        self.assertEqual([p.name for p in (self.root / "skills").iterdir()], [name])

    def test_apm_version_matches_existing_source_and_changelog(self):
        # This product keeps its existing version in SKILL.md metadata, not product.json.
        self.assertEqual(self.manifest["version"], self.src["version"])
        if "version" in self.src["product"]:
            self.assertEqual(self.manifest["version"], self.src["product"]["version"])
        changelog = (self.root / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertRegex(changelog, r"(?m)^## \[" + re.escape(self.manifest["version"]) + r"\] - (initial tag|\d{4}-\d{2}-\d{2})$")

    def test_apm_auto_discovered_skill_present_without_mcp(self):
        self.assertTrue((self.root / "skills" / self.manifest["name"] / "SKILL.md").is_file())
        self.assertNotIn("skills", self.manifest)
        self.assertFalse((self.root / "mcp.json").exists())

    def test_apm_metadata_and_repository_omission(self):
        for key in ("description", "license"):
            self.assertEqual(self.manifest[key], self.src[key])
        self.assertEqual(self.manifest["keywords"], self.src["product"]["keywords"])
        src = copy.deepcopy(self.src)
        src["product"]["repo"] = "<owner>/example"
        self.assertNotIn("repository", json.loads(build.gen_agent_plugins_manifest(src)))
        src["product"]["repo"] = "example-org/example"
        self.assertEqual(json.loads(build.gen_agent_plugins_manifest(src))["repository"],
                         "https://github.com/example-org/example")

    def test_apm_two_builds_are_byte_identical(self):
        def snapshot():
            return {p.relative_to(self.root).as_posix(): p.read_bytes()
                    for p in self.root.rglob("*") if p.is_file()}
        before = snapshot()
        result = subprocess.run(self.command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(before, snapshot())

    def test_apm_check_detects_modified_root_manifest(self):
        path = self.root / "plugin.json"
        original = path.read_bytes()
        try:
            path.write_bytes(original + b"\n")
            result = subprocess.run(self.command + ["--check"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("plugin.json", result.stderr)
        finally:
            path.write_bytes(original)

    def test_apm_readme_sections_are_inside_generated_markers(self):
        for filename in ("README.md", "README.ar.md"):
            text = (self.root / filename).read_text(encoding="utf-8")
            block = text.split(build.INSTALL_START, 1)[1].split(build.INSTALL_END, 1)[0]
            self.assertEqual(text.count("### Agent Plugins 1.0 layout"), 1)
            self.assertIn("### Agent Plugins 1.0 layout", block)
            self.assertIn("plugin.json", block)
            self.assertIn("skills/%s/SKILL.md" % self.src["name"], block)


if __name__ == "__main__":
    unittest.main()
