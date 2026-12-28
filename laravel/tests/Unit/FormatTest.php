<?php

namespace Tests\Unit;

use App\Stats\Format as F;
use PHPUnit\Framework\TestCase;

/** the same answers as the Python functions in scripts/build_pages.py */
class FormatTest extends TestCase
{
    public function test_numbers(): void
    {
        $this->assertSame('1,234,568', F::fmt(1234567.8));
        $this->assertSame('1,000', F::fmt(1000.5));        // rounds half to even, as Python
        $this->assertSame('123.5', F::fmt(123.45));
        $this->assertSame('0.12', F::fmt(0.125));
        $this->assertSame('−4.25', F::fmt(-4.25));
        $this->assertSame('7', F::fmt(7.0));
        $this->assertSame('–', F::fmt(null));
    }

    public function test_periods(): void
    {
        $this->assertSame('Oct 2026', F::plabel('2026-10'));
        $this->assertSame('Q3 2026', F::plabel('2026-Q3'));
        $this->assertSame('5 Jan 2026', F::plabel('2026-01-05'));
        $this->assertSame('2026', F::plabel('2026'));
        $this->assertSame("Jan '88", F::shortPeriod('1988-01'));
        $this->assertSame('2025-10', F::yearAgo('2026-10', 'M'));
    }

    public function test_change(): void
    {
        $this->assertSame(['▲ 10%', 'up'], F::change(110, 100, 'tourists'));
        $this->assertSame(['▼ 0.50 pts', 'down'], F::change(2, 2.5, '%'));
        $this->assertSame(['■ 0%', ''], F::change(5, 5, ''));
        $this->assertSame(['', ''], F::change(5, 0, ''));
    }

    public function test_title_case(): void
    {
        $this->assertSame('Tourist Arrivals by Nationality', F::titleCase('tourist arrivals by nationality'));
        $this->assertSame('GDP at Constant 2019 Prices', F::titleCase('GDP at constant 2019 prices'));
        $this->assertSame('In-Patients: Of the Year', F::titleCase('in-patients: of the year'));
        $this->assertSame('Catch in kg', F::titleCase('catch in kg'));
    }
}
