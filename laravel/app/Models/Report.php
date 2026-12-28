<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;

/** An error report from the form on a series page (POST /api/report). Shown on the site only once approved. */
class Report extends Model
{
    public const KINDS = ['Wrong value', 'Missing value', 'Wrong time period or date', 'Chart or visualisation problem',
        'Wrong unit or data type', 'Wrong series name, label or category', 'Wrong or missing source', 'Duplicate series or values', 'Other'];
    public const STATUSES = ['Open', 'Under review', 'Confirmed', 'Fixed', 'Not an error'];

    protected $guarded = [];

    protected function casts(): array
    {
        return ['email' => 'encrypted', 'closed_at' => 'datetime'];
    }

    public function replies(): HasMany
    {
        return $this->hasMany(ReportReply::class)->orderBy('id');
    }

    /** the public row, as report_row() in scripts/build_pages.py: no email, no "correct figure" */
    public function row(): array
    {
        return ['n' => $this->id, 't' => "{$this->series_id} {$this->series_name}", 'id' => $this->series_id, 's' => $this->status,
            'm' => $this->moderation, 'c' => $this->created_at->format('Y-m-d'), 'd' => $this->updated_at->format('Y-m-d'),
            'x' => $this->closed_at ? $this->closed_at->format('Y-m-d') : '',
            'kind' => $this->kind, 'period' => $this->period, 'problem' => $this->problem];
    }
}
