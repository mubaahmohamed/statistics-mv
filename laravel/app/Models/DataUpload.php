<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

/** Who put a file into the data inbox from the admin portal, and when (the file itself is on GitHub). */
class DataUpload extends Model
{
    protected $primaryKey = 'name';
    public $incrementing = false;
    protected $keyType = 'string';
    protected $guarded = [];
}
