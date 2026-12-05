<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration {
    public function up(): void
    {
        DB::statement('CREATE INDEX CONCURRENTLY idx_orders_created ON orders (created_at)');
        DB::statement('CREATE INDEX idx_orders_email ON orders (email)');
        DB::statement('ALTER TABLE orders ALTER COLUMN status SET NOT NULL');
    }

    public function down(): void
    {
        DB::statement('DROP INDEX idx_orders_created');
    }
};
