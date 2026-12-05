# Safe patterns for Laravel on PostgreSQL

All table and column names are fictional. Verify behavior on your PostgreSQL version.

## Index on a live table

Laravel 12.23 and later:

```php
return new class extends Migration {
    public $withinTransaction = false;

    public function up(): void
    {
        Schema::table('orders', function (Blueprint $table) {
            $table->index('customer_id')->online();
        });
    }
};
```

Earlier versions:

```php
public $withinTransaction = false;

public function up(): void
{
    DB::statement('CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_customer ON orders (customer_id)');
}
```

A failed concurrent build leaves an invalid index. Drop it (`DROP INDEX CONCURRENTLY`) or run `REINDEX INDEX CONCURRENTLY` (PostgreSQL 12+) before retrying.

## NOT NULL column

1. Migration A: add the column `->nullable()`, or with a constant default.
2. Job or migration B: backfill in batches (`WHERE id IN (SELECT id FROM t WHERE col IS NULL LIMIT n)`).
3. Migration C: `ALTER TABLE t ADD CONSTRAINT t_col_nn CHECK (col IS NOT NULL) NOT VALID;`
4. Migration D: `ALTER TABLE t VALIDATE CONSTRAINT t_col_nn;` then `ALTER TABLE t ALTER COLUMN col SET NOT NULL;` (PostgreSQL 12+ skips the scan because the valid check proves it) and drop the check.

## Foreign key

```php
DB::statement('ALTER TABLE orders ADD CONSTRAINT orders_region_fk FOREIGN KEY (region_id) REFERENCES regions (id) NOT VALID');
// next migration:
DB::statement('ALTER TABLE orders VALIDATE CONSTRAINT orders_region_fk');
```

## Rename or drop (expand and contract)

Release 1 adds the new column and writes both. Release 2 moves reads to the new column. Release 3 drops the old one. Never rename and deploy code in a single step.

## Fail fast

Start the migration with `SET lock_timeout = '5s'` (or `SET LOCAL` inside a transaction) and retry the deploy if it times out, instead of letting every query queue behind a waiting ALTER.
