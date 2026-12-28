<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/**
 * What visitors and the admin portal create, which used to live in GitHub issues and Cloudflare KV: error reports and
 * the team's replies, feature ideas, adverts, site settings (the social links) and the log of data uploads. Admin
 * accounts get a role (admin or staff) and their two-factor secret.
 */
return new class extends Migration
{
    public function up(): void
    {
        Schema::table('users', function (Blueprint $t) {
            $t->string('role', 10)->default('staff');             // admin: may change things; staff: may look
            $t->text('two_factor_secret')->nullable();            // encrypted
            $t->timestamp('two_factor_confirmed_at')->nullable();
        });
        Schema::create('reports', function (Blueprint $t) {
            $t->id();                                             // the report's number, as told to the reporter
            $t->string('series_id', 16)->index();
            $t->string('series_name', 300);
            $t->string('kind', 60)->default('');
            $t->string('period', 40)->default('');
            $t->text('problem');
            $t->text('correct');
            $t->text('email')->nullable();                        // encrypted; never shown on the site
            $t->string('status', 20)->default('Open');            // Open, Under review, Confirmed, Fixed, Not an error
            $t->string('moderation', 10)->default('pending');     // pending, approved (shown), rejected
            $t->string('assignee', 200)->default('');
            $t->timestamps();
            $t->timestamp('closed_at')->nullable();
        });
        Schema::create('report_replies', function (Blueprint $t) {
            $t->id();
            $t->foreignId('report_id')->constrained()->cascadeOnDelete();
            $t->text('body');
            $t->string('by', 200)->default('');
            $t->timestamps();
        });
        Schema::create('ideas', function (Blueprint $t) {
            $t->string('id', 13)->primary();                      // sorts by time
            $t->string('kind', 40);
            $t->string('title', 90);
            $t->text('details');
            $t->string('page', 200)->default('');
            $t->string('status', 10)->default('New');
            $t->string('note', 300)->default('');
            $t->string('by', 200)->default('');
            $t->text('email')->nullable();                        // encrypted; only staff see it
            $t->timestamps();
        });
        Schema::create('ads', function (Blueprint $t) {
            $t->string('id', 16)->primary();
            $t->unsignedInteger('position')->default(0);          // the order shown
            $t->string('sponsor', 60);
            $t->string('title', 90)->default('');
            $t->string('link', 500);
            $t->string('start', 10);
            $t->string('end', 10)->default('');
            $t->boolean('paused')->default(false);
            $t->string('img', 20)->default('');                   // the picture's version ('' = none)
            $t->string('img_type', 20)->default('');
            $t->unsignedInteger('clicks')->default(0);
            $t->timestamps();
        });
        Schema::create('settings', function (Blueprint $t) {
            $t->string('key', 60)->primary();
            $t->text('value');                                    // JSON
            $t->timestamps();
        });
        Schema::create('data_uploads', function (Blueprint $t) {
            $t->string('name', 200)->primary();                   // the file's name in the inbox
            $t->string('by', 200);
            $t->string('sha', 64)->default('');
            $t->unsignedBigInteger('size')->default(0);
            $t->string('kind', 10)->default('upload');            // upload, manual or undo
            $t->string('of', 200)->default('');                   // undo: the file it takes back
            $t->timestamps();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('data_uploads');
        Schema::dropIfExists('settings');
        Schema::dropIfExists('ads');
        Schema::dropIfExists('ideas');
        Schema::dropIfExists('report_replies');
        Schema::dropIfExists('reports');
        Schema::table('users', fn (Blueprint $t) => $t->dropColumn(['role', 'two_factor_secret', 'two_factor_confirmed_at']));
    }
};
