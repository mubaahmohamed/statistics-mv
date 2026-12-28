<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

/** A sponsored card on the home page. Its picture is in storage/app/private/promo/<id>. */
class Ad extends Model
{
    public $incrementing = false;
    protected $keyType = 'string';
    protected $guarded = [];

    protected function casts(): array
    {
        return ['paused' => 'boolean'];
    }

    /** live on a day (YYYY-MM-DD, Maldives time): not paused, has a picture, the day within its dates */
    public function isLive(string $day): bool
    {
        return ! $this->paused && $this->img !== '' && $this->start <= $day && ($this->end === '' || $day <= $this->end);
    }

    public static function today(): string
    {
        return gmdate('Y-m-d', time() + 5 * 3600);       // UTC+5
    }

    public function forAdmin(): array
    {
        return ['id' => $this->id, 'sponsor' => $this->sponsor, 'title' => $this->title, 'link' => $this->link, 'start' => $this->start,
            'end' => $this->end, 'paused' => $this->paused, 'img' => $this->img, 'clicks' => $this->clicks];
    }
}
