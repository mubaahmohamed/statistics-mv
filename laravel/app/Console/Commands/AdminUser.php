<?php

namespace App\Console\Commands;

use App\Models\User;
use Illuminate\Console\Command;
use Illuminate\Support\Str;

/**
 * Make or change an admin portal account: php artisan admin:user someone@example.com --role=admin
 * The password is asked for (never on the command line); --password sets a new one; --remove deletes the account.
 * Each sign-in also needs a code emailed to the account's address.
 */
class AdminUser extends Command
{
    protected $signature = 'admin:user {email} {--role= : admin (may change things) or staff (may look)} {--name=}
        {--password : set a new password} {--remove : delete the account}';

    protected $description = 'Make or change an admin portal account';

    public function handle(): int
    {
        $email = Str::lower(trim($this->argument('email')));
        if (! filter_var($email, FILTER_VALIDATE_EMAIL)) {
            $this->error('That is not an email address.');
            return self::FAILURE;
        }
        $user = User::where('email', $email)->first();
        if ($this->option('remove')) {
            $user?->delete();
            $this->info($user ? 'Removed.' : 'There is no such account.');
            return self::SUCCESS;
        }
        $role = $this->option('role');
        if ($role !== null && ! in_array($role, ['admin', 'staff'], true)) {
            $this->error('The role is admin or staff.');
            return self::FAILURE;
        }
        $user ??= new User(['email' => $email, 'role' => $role ?? 'staff', 'name' => $this->option('name') ?: Str::before($email, '@')]);
        if ($role) {
            $user->role = $role;
        }
        if ($this->option('name')) {
            $user->name = $this->option('name');
        }
        if (! $user->exists || $this->option('password')) {
            $pw = (string) $this->secret('Password (at least 12 characters)');
            if (mb_strlen($pw) < 12 || $pw !== (string) $this->secret('The same password again')) {
                $this->error('The passwords are shorter than 12 characters or not the same.');
                return self::FAILURE;
            }
            $user->password = $pw;
        }
        $user->save();
        $this->info("{$user->email}: {$user->role} (signs in with a code emailed to this address)");
        return self::SUCCESS;
    }
}
