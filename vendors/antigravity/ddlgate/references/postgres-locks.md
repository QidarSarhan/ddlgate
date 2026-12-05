# What the locks mean

| Statement (typical) | Lock | Blocks |
|---|---|---|
| `CREATE INDEX` | SHARE | inserts, updates, deletes (reads continue) |
| `CREATE INDEX CONCURRENTLY` | SHARE UPDATE EXCLUSIVE | other schema changes, not normal reads or writes |
| `ALTER TABLE ... ADD COLUMN`, `SET NOT NULL`, `DROP COLUMN`, most `ALTER TABLE` | ACCESS EXCLUSIVE | everything, including reads |
| `ADD FOREIGN KEY` | SHARE ROW EXCLUSIVE on both tables | writes to both tables |
| `VALIDATE CONSTRAINT` | SHARE UPDATE EXCLUSIVE (plus ROW SHARE on the referenced table for a foreign key) | does not block normal reads or writes |
| `DROP INDEX` | ACCESS EXCLUSIVE | everything |
| `DROP INDEX CONCURRENTLY` | Lock mode not established by the reviewed documentation | waits for conflicting transactions; cannot run in a transaction or drop an index backing a constraint |

Queueing is the real danger: a waiting ACCESS EXCLUSIVE request makes later queries wait behind it, even plain SELECTs. Locks are held until the transaction ends, so a long migration transaction extends them.

Version notes: a constant default on ADD COLUMN needs no rewrite from PostgreSQL 11; SET NOT NULL can skip its scan with a validated CHECK from PostgreSQL 12; PostgreSQL 18 supports NOT NULL ... NOT VALID directly. Sources: the PostgreSQL manual (explicit locking, ALTER TABLE, CREATE INDEX).
