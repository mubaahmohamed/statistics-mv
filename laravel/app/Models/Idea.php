<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

/** A feature idea from the "Suggest a feature" form. Never published; staff see it in the admin portal. */
class Idea extends Model
{
    public const KINDS = ['New data or series', 'A new tool or feature', 'Make something easier', 'Other'];
    public const STATUSES = ['New', 'Planned', 'Done', 'Not now'];

    public $incrementing = false;
    protected $keyType = 'string';
    protected $guarded = [];

    protected function casts(): array
    {
        return ['email' => 'encrypted'];
    }

    /** sorts by time, newest largest: the time in base 36 and four random characters */
    public static function newId(): string
    {
        return str_pad(base_convert((string) (int) (microtime(true) * 1000), 10, 36), 9, '0', STR_PAD_LEFT)
            . substr(str_pad(base_convert((string) random_int(0, 36 ** 4 - 1), 10, 36), 4, '0', STR_PAD_LEFT), 0, 4);
    }

    public function forAdmin(): array
    {
        return ['id' => $this->id, 'at' => $this->created_at->toIso8601String(), 'kind' => $this->kind, 'title' => $this->title,
            'details' => $this->details, 'page' => $this->page, 'status' => $this->status, 'note' => $this->note, 'by' => $this->by,
            'email' => $this->email ?? ''];
    }
}
