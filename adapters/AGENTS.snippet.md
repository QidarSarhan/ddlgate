<!-- Paste into your project's AGENTS.md. For tools that read AGENTS.md but not agent skills. -->
## DDLGate

When the task matches the following, read `.agents/skills/ddlgate/SKILL.md` first and follow it:
Check Laravel migrations (and plain SQL migrations) for PostgreSQL lock risks before deploy - indexes built without CONCURRENTLY, NOT NULL columns added to live tables, volatile defaults and type changes that rewrite a table, foreign keys without NOT VALID, risky renames and drops. Use when writing, reviewing or deploying a migration, or when a deploy froze a table. راجع لي migration في Laravel قبل النشر، وشوف مخاطر قفل الجداول في PostgreSQL وهل إضافة index أو NOT NULL ممكن تعطل الطلبات. Not for architecture specs, local secret masking, MENA payment flows, schema equivalence proofs or spreadsheet conversion.

Copy the `ddlgate` skill folder to `.agents/skills/ddlgate/` so the paths above resolve. Run its scripts with `python3 -I` (on Windows: `py -3 -I`); never report a check as passed without the script output.
