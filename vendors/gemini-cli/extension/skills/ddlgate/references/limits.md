# What DDLGate cannot see

- It reads text. Table names built from variables, loops over tables and macros are skipped.
- It does not know table size or traffic. Use `small_tables` for tiny tables.
- It checks `up()` only; `down()` is not scanned.
- It follows the common Laravel Blueprint calls and raw SQL passed to `DB::statement` or `DB::unprepared`. Third-party Blueprint macros are not known.
- It does not run PHP or connect to a database, so it cannot tell whether an index already exists.
- Behavior is described for PostgreSQL. Other databases lock differently.
- A clean run is not proof of zero downtime. Rehearse on a production-sized copy.
- A foreign key on a table created in the same migration is not checked, although it takes a brief lock on the referenced live table.
- `SET NOT NULL` is accepted without a warning on PostgreSQL 12+ only when a `CHECK (col IS NOT NULL)` for the same table and column appears in the scanned files; scan the whole migrations folder so earlier migrations are seen.
- A `lock_timeout` is recognized only as `SET [LOCAL|SESSION] lock_timeout = <non-zero>` written before the first lock-heavy statement.
- PHP 8 named arguments in the Schema::table call (for example table: 'users') are not recognized.

- Unsupported forms can pass silently with zero findings: SQL stored in variables, external files or concatenated strings; callback arrays; macros; dynamic table loops; and named Schema arguments. A zero exit code does not establish that those operations were checked.
- Version-specific advice covers Laravel index creation at 12.23, defaults before PG11 and proving CHECK constraints from PG12. PG18 does not change the NOT NULL suggestion in check output; `explain LS-07` mentions the PG18 option. The default target is PostgreSQL 15.
- The evidence records 151 tests passing on Python 3.11, 3.12 and 3.13. The CI matrix includes Python 3.8, Windows and macOS. To check agent discovery, follow the vendor guide and request the README demo.
- Text findings do not measure actual database locks, execute migrations or retry them.
