"""Rule-by-rule tests. Every table and column name is fictional."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(REPO, "skills", "ddlgate", "scripts"))
import ddlgate as ls  # noqa: E402

SCRIPT = os.path.join(REPO, "skills", "ddlgate", "scripts", "ddlgate.py")


def php(up, extra=""):
    return ("<?php\nuse Illuminate\\Support\\Facades\\DB;\nuse Illuminate\\Support\\Facades\\Schema;\n"
            "return new class extends Migration {\n%s\n    public function up(): void\n    {\n%s\n    }\n"
            "    public function down(): void\n    {\n        Schema::table('orders', function ($t) { $t->dropColumn('x'); });\n    }\n};\n" % (extra, up))


def table(body, tname="orders"):
    return "Schema::table('%s', function (Blueprint $table) {\n%s\n});" % (tname, body)


def scan(src, name="m.php", extra_files=(), **kw):
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for i, (n, body) in enumerate(list(extra_files) + [(name, src)]):
            p = os.path.join(d, "%02d_%s" % (i, n))
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(body)
            paths.append(p)
        res, _ = ls.run_check(paths, **kw)
        return [f.rule for f in res if f.file == paths[-1]]


class Indexes(unittest.TestCase):
    def test_plain_index_flagged(self):
        self.assertIn("LS-01", scan(php(table("$table->index('a');"))))

    def test_unique_column_modifier_flagged(self):
        self.assertIn("LS-01", scan(php(table("$table->string('a')->nullable()->unique();"))))

    def test_online_inside_transaction(self):
        self.assertIn("LS-02", scan(php(table("$table->index('a')->online();"))))

    def test_online_with_flag_is_clean(self):
        self.assertNotIn("LS-01", scan(php(table("$table->index('a')->online();"), "public $withinTransaction = false;")))
        self.assertNotIn("LS-02", scan(php(table("$table->index('a')->online();"), "public $withinTransaction = false;")))

    def test_create_table_indexes_are_fine(self):
        self.assertEqual(scan(php("Schema::create('invoices', function (Blueprint $table) {\n$table->id();\n$table->string('n')->unique();\n$table->index('n');\n});")), [])

    def test_raw_index(self):
        r = scan(php("DB::statement('CREATE INDEX i ON orders (a)');"))
        self.assertIn("LS-03", r)

    def test_raw_concurrently_needs_flag(self):
        sql = "DB::statement('CREATE INDEX CONCURRENTLY i ON orders (a)');"
        self.assertIn("LS-02", scan(php(sql)))
        self.assertNotIn("LS-02", scan(php(sql, "public $withinTransaction = false;")))

    def test_laravel_version_changes_advice(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.php")
            with open(p, "w") as fh:
                fh.write(php(table("$table->index('a');")))
            old, _ = ls.run_check([p], laravel=(11, 0))
            new, _ = ls.run_check([p], laravel=(12, 23))
            self.assertIn("no ->online()", [f for f in old if f.rule == "LS-01"][0].fix)
            self.assertIn("Add ->online()", [f for f in new if f.rule == "LS-01"][0].fix)


class Columns(unittest.TestCase):
    def test_not_null_without_default(self):
        self.assertIn("LS-04", scan(php(table("$table->string('s');"))))

    def test_nullable_ok(self):
        self.assertNotIn("LS-04", scan(php(table("$table->string('s')->nullable();"))))

    def test_constant_default_ok(self):
        r = scan(php(table("$table->boolean('b')->default(false);")))
        self.assertNotIn("LS-04", r)
        self.assertNotIn("LS-05", r)

    def test_volatile_default(self):
        self.assertIn("LS-05", scan(php(table("$table->uuid('u')->default(DB::raw('gen_random_uuid()'));"))))

    def test_identity_column(self):
        self.assertIn("LS-05", scan(php(table("$table->bigIncrements('n');"))))

    def test_old_postgres_default_rewrites(self):
        src = php(table("$table->boolean('b')->default(false);"))
        self.assertIn("LS-05", scan(src, pg=10))
        self.assertNotIn("LS-05", scan(src, pg=11))

    def test_type_change(self):
        self.assertIn("LS-06", scan(php(table("$table->text('s')->change();"))))

    def test_not_null_change(self):
        self.assertIn("LS-07", scan(php(table("$table->string('s')->nullable(false)->change();"))))

    def test_timestamps_nullable(self):
        self.assertNotIn("LS-04", scan(php(table("$table->timestamps();"))))


class Constraints(unittest.TestCase):
    def test_foreign_key(self):
        self.assertIn("LS-08", scan(php(table("$table->foreignId('r')->nullable()->constrained();"))))

    def test_raw_fk_not_valid_ok(self):
        sql = "DB::statement('ALTER TABLE orders ADD CONSTRAINT f FOREIGN KEY (r) REFERENCES regions (id) NOT VALID');"
        self.assertNotIn("LS-08", scan(php(sql)))

    def test_raw_fk_valid_flagged(self):
        sql = "DB::statement('ALTER TABLE orders ADD CONSTRAINT f FOREIGN KEY (r) REFERENCES regions (id)');"
        self.assertIn("LS-08", scan(php(sql)))

    def test_set_not_null(self):
        self.assertIn("LS-07", scan(php("DB::statement('ALTER TABLE orders ALTER COLUMN s SET NOT NULL');")))

    def test_validate_in_same_transaction(self):
        sql = ("DB::statement('ALTER TABLE orders ADD CONSTRAINT f CHECK (a > 0) NOT VALID');\n"
               "DB::statement('ALTER TABLE orders VALIDATE CONSTRAINT f');")
        self.assertIn("LS-14", scan(php(sql)))
        self.assertNotIn("LS-14", scan(php(sql, "public $withinTransaction = false;")))


class RenamesDropsAndMore(unittest.TestCase):
    def test_rename(self):
        self.assertIn("LS-09", scan(php(table("$table->renameColumn('a', 'b');"))))
        self.assertIn("LS-09", scan(php("Schema::rename('a', 'b');")))

    def test_drops(self):
        self.assertIn("LS-10", scan(php(table("$table->dropColumn('a');"))))
        self.assertIn("LS-10", scan(php("Schema::dropIfExists('orders');")))

    def test_drop_index(self):
        self.assertIn("LS-11", scan(php(table("$table->dropIndex('i');"))))
        self.assertIn("LS-11", scan(php("DB::statement('DROP INDEX i');")))

    def test_backfill_with_schema_change(self):
        src = php(table("$table->string('s')->nullable();") + "\nDB::table('orders')->update(['s' => 'x']);")
        self.assertIn("LS-12", scan(src))

    def test_backfill_alone_is_fine(self):
        self.assertNotIn("LS-12", scan(php("DB::table('orders')->update(['s' => 'x']);")))

    def test_lock_timeout(self):
        heavy = table("$table->renameColumn('a', 'b');")
        self.assertIn("LS-13", scan(php(heavy)))
        self.assertNotIn("LS-13", scan(php("DB::statement(\"SET lock_timeout = '5s'\");\n" + heavy)))


class WaiversAndConfig(unittest.TestCase):
    def test_waiver_with_reason(self):
        src = php(table("// ddlgate-ignore LS-09: old name unused since release 3\n$table->renameColumn('a', 'b');"))
        self.assertNotIn("LS-09", scan(src))

    def test_waiver_without_reason(self):
        src = php(table("// ddlgate-ignore LS-09\n$table->renameColumn('a', 'b');"))
        r = scan(src)
        self.assertIn("LS-00", r)
        self.assertIn("LS-09", r)

    def test_file_wide_waiver(self):
        src = "// ddlgate-ignore-file LS-09: scratch schema\n" + php(table("$table->renameColumn('a', 'b');"))
        self.assertNotIn("LS-09", scan(src))

    def test_small_tables_skip_size_rules_only(self):
        src = php(table("$table->index('a');\n$table->string('s');"))
        r = scan(src, small=["orders"])
        self.assertNotIn("LS-01", r)
        self.assertIn("LS-04", r)

    def test_ignore_list(self):
        self.assertNotIn("LS-01", scan(php(table("$table->index('a');")), ignore=["LS-01"]))

    def test_comments_and_strings_are_not_code(self):
        src = php("// $table->index('a');\n/* Schema::table('orders', fn($t) => $t->dropColumn('a')); */\n$x = \"$table->index('b')\";")
        self.assertEqual(scan(src), [])


class SqlFiles(unittest.TestCase):
    def test_plain_sql(self):
        r = scan("ALTER TABLE accounts ADD COLUMN plan text NOT NULL;\nCREATE INDEX i ON accounts (plan);\n", "m.sql")
        self.assertIn("LS-04", r)
        self.assertIn("LS-03", r)

    def test_sql_waiver(self):
        r = scan("-- ddlgate-ignore-file LS-03: tiny table\nCREATE INDEX i ON accounts (plan);\n", "m.sql")
        self.assertNotIn("LS-03", r)

    def test_concurrently_in_explicit_transaction(self):
        self.assertIn("LS-02", scan("BEGIN;\nCREATE INDEX CONCURRENTLY i ON accounts (plan);\nCOMMIT;\n", "m.sql"))

    def test_create_table_is_fine(self):
        self.assertEqual(scan("CREATE TABLE notes (id bigint);\nCREATE INDEX i ON notes (id);\n", "m.sql"), [])


class Cli(unittest.TestCase):
    def run_cli(self, *args, cwd=None):
        return subprocess.run([sys.executable, "-I", SCRIPT] + list(args), capture_output=True, text=True,
                              encoding="utf-8", cwd=cwd)

    def test_exit_codes(self):
        self.assertEqual(self.run_cli("check", os.path.join(REPO, "examples", "safe")).returncode, 0)
        self.assertEqual(self.run_cli("check", os.path.join(REPO, "examples", "unsafe")).returncode, 1)
        self.assertEqual(self.run_cli("check", os.path.join(REPO, "examples", "unsafe"), "--fail-on", "never").returncode, 0)
        self.assertEqual(self.run_cli("check", "/no/such/path").returncode, 2)

    def test_json(self):
        r = self.run_cli("check", os.path.join(REPO, "examples", "unsafe"), "--format", "json", "--laravel-version", "11.5")
        data = json.loads(r.stdout)
        self.assertEqual(data["laravel_version"], "11.5")
        self.assertTrue(all({"rule", "severity", "line", "fix"} <= set(f) for f in data["findings"]))

    def test_rules_and_explain(self):
        self.assertEqual(len(self.run_cli("rules").stdout.strip().splitlines()), len(ls.RULES))
        self.assertIn("CONCURRENTLY", self.run_cli("explain", "ls-01").stdout)
        self.assertEqual(self.run_cli("explain", "LS-99").returncode, 2)

    def test_version_detection_from_composer(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "database", "migrations"))
            with open(os.path.join(d, "composer.json"), "w") as fh:
                fh.write(json.dumps({"require": {"laravel/framework": "^12.30"}}))
            with open(os.path.join(d, "database", "migrations", "m.php"), "w") as fh:
                fh.write(php(table("$table->index('a');")))
            data = json.loads(self.run_cli("check", "database/migrations", "--format", "json", cwd=d).stdout)
            self.assertEqual(data["laravel_version"], "12.30")

    def test_bad_config(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "c.json")
            with open(c, "w") as fh:
                fh.write("[1]")
            self.assertEqual(self.run_cli("check", os.path.join(REPO, "examples", "safe"), "--config", c).returncode, 2)

    def test_composer_lock_version_and_precedence(self):
        with tempfile.TemporaryDirectory() as d:
            migrations = os.path.join(d, "database", "migrations")
            os.makedirs(migrations)
            with open(os.path.join(migrations, "m.php"), "w", encoding="utf-8") as fh:
                fh.write(php(table("$table->index('a');")))
            with open(os.path.join(d, "composer.lock"), "w", encoding="utf-8") as fh:
                json.dump({"packages": [{"name": "laravel/framework", "version": "v12.30.1"}]}, fh)
            # Exercise the lock alone, then a conflicting manifest at the same root.
            for manifest in (False, True):
                with self.subTest(manifest=manifest):
                    if manifest:
                        with open(os.path.join(d, "composer.json"), "w", encoding="utf-8") as fh:
                            json.dump({"require": {"laravel/framework": "^11.5"}}, fh)
                    result = self.run_cli("check", "database/migrations", "--format", "json", cwd=d)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    data = json.loads(result.stdout)
                    self.assertEqual(data["laravel_version"], "12.30")
                    index = next(f for f in data["findings"] if f["rule"] == "LS-01")
                    self.assertTrue(index["fix"].startswith("Add ->online()"), index["fix"])

    def test_composer_lock_without_framework_falls_back_to_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "composer.lock"), "w", encoding="utf-8") as fh:
                json.dump({"packages": []}, fh)
            with open(os.path.join(d, "composer.json"), "w", encoding="utf-8") as fh:
                json.dump({"require": {"laravel/framework": "^11.5"}}, fh)
            self.assertEqual(ls.detect_laravel([d]), (11, 5))

    def test_fail_on_warn_threshold_with_warning_only_and_clean_input(self):
        with tempfile.TemporaryDirectory() as d:
            migration = os.path.join(d, "m.php")
            for warning in (True, False):
                with open(migration, "w", encoding="utf-8") as fh:
                    fh.write(php(table("$table->string('s')->nullable();")) if warning else php(""))
                for threshold, code in ((None, 0), ("error", 0), ("warn", int(warning)), ("never", 0)):
                    with self.subTest(warning=warning, threshold=threshold):
                        args = [] if threshold is None else ["--fail-on", threshold]
                        result = self.run_cli("check", migration, "--format", "json", *args, cwd=d)
                        self.assertEqual(result.returncode, code, result.stderr)
                        findings = json.loads(result.stdout)["findings"]
                        self.assertEqual([(f["rule"], f["severity"]) for f in findings],
                                         [("LS-13", "warn")] if warning else [])


class Hygiene(unittest.TestCase):
    def test_no_imports_beyond_stdlib_and_no_network_or_exec(self):
        import ast
        with open(SCRIPT, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom):
                mods.add((n.module or "").split(".")[0])
        # The bounded input reader uses stat.S_ISREG to reject special files.
        self.assertLessEqual(mods, {"argparse", "json", "os", "re", "stat", "sys"})


class Week14DDLGate(unittest.TestCase):
    def test_decimal_timeout(self):
        for value in ("0.5s", "2.5s"):
            self.assertEqual(ls.timeout_offset("SET LOCAL lock_timeout = '%s';" % value), 0)
        self.assertIsNone(ls.timeout_offset("SET LOCAL lock_timeout = '0.0s';"))

    def test_check_proof_requires_validation_on_same_table(self):
        ddl = "ALTER TABLE orders ADD CONSTRAINT nn CHECK (code IS NOT NULL) NOT VALID;"
        change = "ALTER TABLE orders ALTER COLUMN code SET NOT NULL;"
        self.assertIn("LS-07", scan(ddl + change, name="m.sql", pg=15))
        commented = "-- ALTER TABLE orders VALIDATE CONSTRAINT nn;\n"
        self.assertIn("LS-07", scan(ddl + "\n" + commented + change, name="m.sql", pg=15))
        self.assertIn("LS-07", scan(ddl + "ALTER TABLE other VALIDATE CONSTRAINT nn;" + change, name="m.sql", pg=15))
        self.assertNotIn("LS-07", scan(ddl + "ALTER TABLE orders VALIDATE CONSTRAINT nn;" + change, name="m.sql", pg=15))

    def test_raw_drop_constraint(self):
        findings = scan("ALTER TABLE orders DROP CONSTRAINT IF EXISTS nn;", name="m.sql")
        self.assertIn("LS-11", findings)
        self.assertNotIn("LS-10", findings)

    def test_laravel_stops_at_repository_or_given_root(self):
        with tempfile.TemporaryDirectory() as parent:
            with open(os.path.join(parent, "composer.json"), "w", encoding="utf-8") as fh:
                json.dump({"require": {"laravel/framework": "^11.5"}}, fh)
            repo = os.path.join(parent, "repo")
            migrations = os.path.join(repo, "database", "migrations")
            os.makedirs(migrations)
            self.assertIsNone(ls.detect_laravel([migrations], repo))
            os.mkdir(os.path.join(repo, ".git"))
            self.assertIsNone(ls.detect_laravel([migrations]))
            with open(os.path.join(repo, "composer.json"), "w", encoding="utf-8") as fh:
                json.dump({"require": {"laravel/framework": "^12.1"}}, fh)
            self.assertEqual(ls.detect_laravel([migrations]), (12, 1))

if __name__ == "__main__":
    unittest.main()


class Shapes(unittest.TestCase):
    def test_arrow_function(self):
        src = php("Schema::table('orders', fn (Blueprint $table) => $table->index('a'));")
        self.assertIn("LS-01", scan(src))

    def test_static_closure_and_use(self):
        src = php("Schema::table('orders', static function (Blueprint $table) use ($x) {\n$table->renameColumn('a','b');\n});")
        self.assertIn("LS-09", scan(src))

    def test_dynamic_table_name_is_skipped_not_crashed(self):
        self.assertEqual(scan(php("Schema::table(self::TABLE, function ($t) { $t->index('a'); });")), [])

    def test_crlf_and_bom(self):
        src = "﻿" + php(table("$table->index('a');")).replace("\n", "\r\n")
        self.assertIn("LS-01", scan(src))

    def test_no_up_method(self):
        self.assertEqual(scan("<?php\nclass A {}\n"), [])

    def test_heredoc_sql(self):
        src = php("DB::unprepared(<<<SQL\nCREATE INDEX i ON orders (a);\nSQL);")
        self.assertIn("LS-03", scan(src))


NT = "public $withinTransaction = false;"


class ReviewFixes(unittest.TestCase):
    """Reproductions from the independent Codex review (2026-11-14); each one failed before the fix."""

    def test_typed_closure_is_scanned(self):
        self.assertIn("LS-01", scan(php("Schema::table('orders', function (Blueprint $t): void {\n$t->index('c');\n});")))

    def test_assignment_statements_are_scanned(self):
        self.assertIn("LS-04", scan(php(table("$column = $table->string('required');"))))

    def test_morphs_create_an_index(self):
        for m in ("morphs", "nullableMorphs", "uuidMorphs", "nullableUlidMorphs"):
            self.assertIn("LS-01", scan(php(table("$table->%s('owner');" % m))), m)

    def test_online_false_is_not_concurrent(self):
        self.assertIn("LS-01", scan(php(table("$table->index('c')->online(false);"), NT)))

    def test_primary_key_online_does_not_help(self):
        r = scan(php(table("$table->primary('id')->online();"), NT))
        self.assertIn("LS-01", r)

    def test_quoted_schema_qualified_table(self):
        self.assertIn("LS-04", scan(php("DB::statement('ALTER TABLE \"public\".\"orders\" ADD COLUMN x integer NOT NULL');")))

    def test_add_without_column_keyword(self):
        self.assertIn("LS-04", scan(php("DB::statement('ALTER TABLE orders ADD x integer NOT NULL');")))

    def test_same_line_statement_batch(self):
        self.assertIn("LS-03", scan(php("DB::unprepared('SET lock_timeout = 5000; CREATE INDEX i ON orders (c)');")))

    def test_multi_action_alter_validate_does_not_hide_rewrite(self):
        sql = "DB::statement('ALTER TABLE orders VALIDATE CONSTRAINT ck, ADD COLUMN x double precision DEFAULT random()');"
        self.assertIn("LS-05", scan(php(sql)))

    def test_not_valid_covers_only_its_own_constraint(self):
        sql = "DB::statement('ALTER TABLE orders ADD CHECK (a > 0) NOT VALID, ADD CHECK (b > 0)');"
        self.assertIn("LS-08", scan(php(sql)))

    def test_guarded_create_does_not_hide_later_changes(self):
        src = php("if (!Schema::hasTable('orders')) {\nSchema::create('orders', function ($t) { $t->id(); });\n}\n" + table("$table->index('id');"))
        self.assertIn("LS-01", scan(src))

    def test_null_default_is_not_a_default(self):
        self.assertIn("LS-04", scan(php(table("$table->string('x')->default(null);"))))

    def test_use_current_on_old_postgres(self):
        self.assertIn("LS-05", scan(php(table("$table->timestamp('x')->useCurrent();")), pg=10))

    def test_timeout_after_the_lock_does_not_count(self):
        src = php(table("$table->renameColumn('a', 'b');") + "\nDB::statement('SET lock_timeout = 0');")
        self.assertIn("LS-13", scan(src))
        src = php(table("$table->renameColumn('a', 'b');") + "\nDB::statement(\"SET lock_timeout = '5s'\");")
        self.assertIn("LS-13", scan(src))

    def test_column_named_lock_timeout_is_not_a_timeout(self):
        self.assertIn("LS-13", scan(php(table("$table->renameColumn('a', 'lock_timeout');"))))

    def test_timeout_before_the_lock_counts(self):
        src = php("DB::statement(\"SET LOCAL lock_timeout = '5s'\");\n" + table("$table->renameColumn('a', 'b');"))
        self.assertNotIn("LS-13", scan(src))

    def test_string_default_that_looks_like_sql_is_a_literal(self):
        self.assertNotIn("LS-05", scan(php(table("$table->text('e')->nullable()->default('random()');"))))

    def test_virtual_generated_column_is_not_a_rewrite(self):
        sql = "DB::statement('ALTER TABLE orders ADD COLUMN d integer GENERATED ALWAYS AS (a * 2) VIRTUAL');"
        self.assertNotIn("LS-05", scan(php(sql)))

    def test_stored_generated_column_still_flagged(self):
        sql = "DB::statement('ALTER TABLE orders ADD COLUMN d integer GENERATED ALWAYS AS (a * 2) STORED');"
        self.assertIn("LS-05", scan(php(sql)))

    def test_set_not_null_after_a_proving_check_is_fine(self):
        proof = ("2025_proof.php", php("DB::statement('ALTER TABLE orders ADD CONSTRAINT orders_c_nn CHECK (c IS NOT NULL)');", NT))
        sql = "DB::statement('ALTER TABLE orders ALTER COLUMN c SET NOT NULL');"
        self.assertNotIn("LS-07", scan(php(sql), extra_files=[proof], pg=15))
        self.assertIn("LS-07", scan(php(sql), extra_files=[proof], pg=11))
        self.assertIn("LS-07", scan(php(sql)))

    def test_backfill_warning_needs_a_transaction(self):
        src = php(table("$table->integer('x')->nullable();") + "\nDB::table('orders')->where('id', 1)->update(['x' => 1]);", NT)
        self.assertNotIn("LS-12", scan(src))

    def test_bad_config_values_exit_2_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as d:
            for body in ('{"pg_version": "15"}', '{"small_tables": null}', '{"ignore": [1]}', '{"laravel_version": 12}'):
                c = os.path.join(d, "c.json")
                with open(c, "w") as fh:
                    fh.write(body)
                r = subprocess.run([sys.executable, "-I", SCRIPT, "check", os.path.join(REPO, "examples", "safe"), "--config", c],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 2, body)
                self.assertNotIn("Traceback", r.stderr)

    def test_odd_composer_json_does_not_crash(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "database", "migrations"))
            with open(os.path.join(d, "composer.json"), "w") as fh:
                fh.write("[]")
            with open(os.path.join(d, "database", "migrations", "m.php"), "w") as fh:
                fh.write(php(table("$table->index('a');")))
            r = subprocess.run([sys.executable, "-I", SCRIPT, "check", "database/migrations"], cwd=d, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertNotIn("Traceback", r.stderr)


class SecondReview(unittest.TestCase):
    """Reproductions from the independent Antigravity review (2026-11-14), after checking each against the code."""

    def test_guarded_statements_are_scanned(self):
        src = php(table("if (!Schema::hasColumn('orders', 'role')) {\n$table->string('role');\n} else {\n$table->index('x');\n}"))
        r = scan(src)
        self.assertIn("LS-04", r)
        self.assertIn("LS-01", r)

    def test_strings_containing_else_or_braces_survive_flattening(self):
        self.assertIn("LS-04", scan(php(table("$table->string('else{}');"))))

    def test_references_on_any_column(self):
        self.assertIn("LS-08", scan(php(table("$table->unsignedBigInteger('c')->nullable()->references('id')->on('customers');"))))

    def test_fulltext_and_spatial_modifiers(self):
        self.assertIn("LS-01", scan(php(table("$table->text('body')->nullable()->fullText();"))))

    def test_add_column_generic(self):
        self.assertIn("LS-04", scan(php(table("$table->addColumn('citext', 'email');"))))

    def test_raw_create_index_without_a_name(self):
        self.assertIn("LS-03", scan(php("DB::statement('CREATE INDEX ON users (email)');")))

    def test_raw_add_unique_and_primary_key(self):
        self.assertIn("LS-03", scan(php("DB::statement('ALTER TABLE accounts ADD CONSTRAINT a_u UNIQUE (email)');")))
        self.assertNotIn("LS-03", scan(php("DB::statement('ALTER TABLE accounts ADD CONSTRAINT a_u UNIQUE USING INDEX a_idx');")))

    def test_column_named_like_default_still_not_null(self):
        self.assertIn("LS-04", scan("ALTER TABLE users ADD COLUMN is_default boolean NOT NULL;\n", "m.sql"))

    def test_rename_constraint_is_quiet(self):
        self.assertNotIn("LS-09", scan(php("DB::statement('ALTER TABLE users RENAME CONSTRAINT a TO b');")))

    def test_seed_rows_into_a_new_table_are_not_a_backfill(self):
        src = php("Schema::create('statuses', function ($t) { $t->id(); });\nDB::table('statuses')->insert([['name' => 'a']]);\n" + table("$table->string('n')->nullable();"))
        self.assertNotIn("LS-12", scan(src))

    def test_schema_qualified_created_table(self):
        src = php("Schema::create('tenant.logs', function ($t) { $t->id(); });\nSchema::table('tenant.logs', function ($t) { $t->index('id'); });")
        self.assertEqual(scan(src), [])

    def test_this_within_transaction_in_constructor(self):
        src = php("DB::statement('CREATE INDEX CONCURRENTLY i ON users (e)');", "public function __construct() { $this->withinTransaction = false; }")
        self.assertNotIn("LS-02", scan(src))

    def test_semicolon_inside_a_string_literal(self):
        sql = "COMMENT ON TABLE users IS 'status: 1; active: 2;';\nALTER TABLE users ADD COLUMN age integer NOT NULL;\n"
        self.assertIn("LS-04", scan(sql, "m.sql"))

    def test_dollar_quoted_function_body_is_one_statement(self):
        sql = "CREATE FUNCTION f() RETURNS trigger AS $$ BEGIN RETURN NEW; END; $$ LANGUAGE plpgsql;\nCREATE INDEX i ON users (e);\n"
        r = scan(sql, "m.sql")
        self.assertEqual(r.count("LS-03"), 1)

    def test_statements_on_other_variables_are_ignored(self):
        self.assertEqual(scan(php(table("$helper->renameColumn('a', 'b');"))), [])

    def test_uuid_v7_default_is_volatile(self):
        self.assertIn("LS-05", scan(php(table("$table->uuid('i')->default(DB::raw('uuidv7()'));"))))

    def test_dropping_a_unique_does_not_advise_drop_index_concurrently(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.php")
            with open(p, "w") as fh:
                fh.write(php(table("$table->dropUnique('u');")))
            res, _ = ls.run_check([p])
            fix = [f for f in res if f.rule == "LS-11"][0].fix
            self.assertNotIn("DROP INDEX CONCURRENTLY", fix)

    def test_concurrently_modifier_from_the_enhanced_package(self):
        self.assertNotIn("LS-01", scan(php(table("$table->index('a')->concurrently();"), NT)))
