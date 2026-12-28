<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

/** Site settings kept as JSON by key (the social media links). */
class Setting extends Model
{
    protected $primaryKey = 'key';
    public $incrementing = false;
    protected $keyType = 'string';
    protected $guarded = [];

    public static function read(string $key, mixed $default = null): mixed
    {
        $row = static::find($key);
        return $row ? json_decode($row->value, true) : $default;
    }

    public static function write(string $key, mixed $value): void
    {
        static::updateOrCreate(['key' => $key], ['value' => json_encode($value, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE)]);
    }
}
