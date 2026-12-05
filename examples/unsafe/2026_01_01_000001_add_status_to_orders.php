<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration {
    public function up(): void
    {
        Schema::table('orders', function (Blueprint $table) {
            $table->string('status');                      // NOT NULL, no default
            $table->uuid('public_id')->default(DB::raw('gen_random_uuid()'));
            $table->index('customer_id');                  // blocks writes
            $table->foreignId('region_id')->constrained(); // validates every row
            $table->renameColumn('total', 'grand_total');
        });
        DB::table('orders')->update(['status' => 'new']);
    }

    public function down(): void
    {
        Schema::table('orders', function (Blueprint $table) {
            $table->dropColumn('status');
        });
    }
};
