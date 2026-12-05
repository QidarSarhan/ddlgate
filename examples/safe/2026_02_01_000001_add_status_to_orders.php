<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration {
    public $withinTransaction = false;

    public function up(): void
    {
        DB::statement("SET lock_timeout = '5s'");
        Schema::table('orders', function (Blueprint $table) {
            $table->string('status')->nullable();
            $table->boolean('archived')->default(false);   // constant default: fast on PostgreSQL 11+
        });
        DB::statement('CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_customer ON orders (customer_id)');
        DB::statement('ALTER TABLE orders ADD CONSTRAINT orders_region_fk FOREIGN KEY (region_id) REFERENCES regions (id) NOT VALID');
    }

    public function down(): void
    {
        Schema::table('orders', function (Blueprint $table) {
            $table->dropColumn(['status', 'archived']); // ddlgate-ignore LS-10: rollback of our own additions
        });
    }
};
