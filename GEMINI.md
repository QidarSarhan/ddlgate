# DDLGate

This extension bundles the `ddlgate` agent skill in `skills/ddlgate/`.

Activate the skill when: Check Laravel migrations (and plain SQL migrations) for PostgreSQL lock risks before deploy - indexes built without CONCURRENTLY, NOT NULL columns added to live tables, volatile defaults and type changes that rewrite a table, foreign keys without NOT VALID, risky renames and drops. Use when writing, reviewing or deploying a migration, or when a deploy froze a table. راجع لي migration في Laravel قبل النشر، وشوف مخاطر قفل الجداول في PostgreSQL وهل إضافة index أو NOT NULL ممكن تعطل الطلبات. Not for architecture specs, local secret masking, MENA payment flows, schema equivalence proofs or spreadsheet conversion.

Its scripts live in `skills/ddlgate/scripts/` inside this extension's directory. Run them with `python3 -I` from the skill directory (on Windows: `py -3 -I`). They need Python 3.8+ and the standard library only, and make no network calls.

Never report a check as passed unless the script printed that result for the current files.
