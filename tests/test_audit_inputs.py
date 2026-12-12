"""Regression coverage for scanner input handling and ordered CHECK proofs."""
import contextlib
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_ddlgate import ls, php, scan


class InputAuditTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.inputs = self.root / "migrations"
        self.inputs.mkdir()
        self.migration = self.inputs / "01.sql"
        self.migration.write_text("SELECT 1;", encoding="utf-8")

    def check(self, *args):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(io.StringIO()):
            code = ls.main(["check", *map(str, args)])
        return code, stderr.getvalue()

    def assert_input_error(self, fragment, path, *args):
        code, error = self.check(*args)
        self.assertEqual(code, 2, error)
        self.assertIn(fragment, error)
        self.assertIn(str(path), error)

    def link(self, path, target, directory=False):
        try:
            path.symlink_to(target, target_is_directory=directory)
        except (OSError, NotImplementedError) as exc:
            self.skipTest("symlinks unavailable: %s" % exc)

    def test_migration_cap_is_in_bytes(self):
        self.migration.write_bytes("é".encode("utf-8") * 4)
        with patch.object(ls, "MAX_MIGRATION_BYTES", 8):
            self.assertEqual(self.check(self.inputs)[0], 0)
            with self.migration.open("ab") as output:
                output.write(b" ")
            self.assert_input_error("exceeds 8 byte limit", self.migration, self.inputs, "--fail-on", "never")

    def test_config_cap(self):
        config = self.inputs / "ddlgate.json"
        config.write_bytes(b"{}" + b" " * 7)
        with patch.object(ls, "MAX_METADATA_BYTES", 8):
            self.assert_input_error("exceeds 8 byte limit", config, self.inputs, "--config", config)

    def test_composer_metadata_cap(self):
        for name in ("composer.lock", "composer.json"):
            with self.subTest(name=name), patch.object(ls, "MAX_METADATA_BYTES", 8):
                metadata = self.inputs / name
                metadata.write_bytes(b"{}" + b" " * 7)
                self.assert_input_error("exceeds 8 byte limit", metadata, self.inputs)
                metadata.unlink()

    def test_external_migration_link_from_directory_and_explicit_file(self):
        sibling = self.root / "migrations-backup"
        sibling.mkdir()
        outside = sibling / "other.sql"
        outside.write_bytes(b"SELECT 2;")
        link = self.inputs / "02.sql"
        self.link(link, outside)
        for path in (self.inputs, link):
            self.assert_input_error("outside input directory", link, path)

    def test_external_directory_link(self):
        outside = self.root / "other"
        outside.mkdir()
        link = self.inputs / "nested"
        self.link(link, outside, directory=True)
        self.assert_input_error("outside input directory", link, self.inputs)
        self.assert_input_error("outside input directory", link, link)

    def test_internal_migration_link(self):
        link = self.inputs / "02.sql"
        self.link(link, self.migration)
        self.assertEqual(self.check(self.inputs)[0], 0)

    def test_external_metadata_links(self):
        outside = self.root / "outside.json"
        outside.write_bytes(b"{}")
        config = self.inputs / "ddlgate.json"
        self.link(config, outside)
        self.assert_input_error("outside input directory", config, self.inputs, "--config", config)
        composer = self.inputs / "composer.json"
        self.link(composer, outside)
        self.assert_input_error("outside input directory", composer, self.inputs)

    def test_size_change_during_read_is_an_input_error(self):
        status = self.migration.stat()
        changed = SimpleNamespace(st_size=status.st_size + 1,
                                  st_mtime_ns=status.st_mtime_ns,
                                  st_ctime_ns=status.st_ctime_ns)
        with patch.object(ls.os, "fstat", side_effect=[status, changed]):
            self.assert_input_error("changed while reading", self.migration, self.migration)


class CheckProofAuditTests(unittest.TestCase):
    add = "ALTER TABLE orders ADD CONSTRAINT nn CHECK (code IS NOT NULL)"
    set_not_null = "ALTER TABLE orders ALTER COLUMN code SET NOT NULL;"
    validate = "ALTER TABLE orders VALIDATE CONSTRAINT nn;"
    drop = "ALTER TABLE orders DROP CONSTRAINT IF EXISTS nn;"

    def test_later_migration_does_not_prove_earlier_change(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            early = root / "01.sql"
            early.write_text(self.set_not_null, encoding="utf-8")
            late = root / "02.sql"
            late.write_text(self.add + ";", encoding="utf-8")
            for paths in ([str(root)], [str(late), str(early)]):
                findings, _ = ls.run_check(paths)
                self.assertIn(("LS-07", str(early)), [(f.rule, f.file) for f in findings])

    def test_validation_must_follow_add_and_precede_set(self):
        add = self.add + " NOT VALID;"
        self.assertIn("LS-07", scan(add + self.set_not_null + self.validate, name="m.sql"))
        self.assertIn("LS-07", scan(self.validate + add + self.set_not_null, name="m.sql"))
        self.assertNotIn("LS-07", scan(add + self.validate + self.set_not_null, name="m.sql"))

    def test_dropped_constraint_is_not_proof(self):
        same_statement = self.set_not_null[:-1] + ", DROP CONSTRAINT nn;"
        self.assertIn("LS-07", scan(self.add + ";" + same_statement, name="m.sql"))
        self.assertIn("LS-07", scan(self.add + ";" + self.drop + self.set_not_null, name="m.sql"))
        self.assertNotIn("LS-07", scan(self.add + ";" + self.set_not_null + self.drop, name="m.sql"))

    def test_php_down_cannot_supply_proof(self):
        first = php("").replace("Schema::table('orders', function ($t) { $t->dropColumn('x'); });",
                                "DB::statement('%s');" % self.add)
        second = php("DB::statement('%s');" % self.set_not_null)
        self.assertIn("LS-07", scan(second, extra_files=[("first.php", first)]))

    def test_constraint_in_other_schema_is_not_proof(self):
        other = self.add.replace("TABLE orders", "TABLE archived.orders")
        self.assertIn("LS-07", scan(other + ";" + self.set_not_null, name="m.sql"))
