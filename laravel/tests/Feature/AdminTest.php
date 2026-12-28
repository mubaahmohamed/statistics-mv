<?php

namespace Tests\Feature;

use App\Models\Ad;
use App\Models\Idea;
use App\Models\Report;
use App\Models\User;
use PragmaRX\Google2FA\Google2FA;
use Tests\TestCase;

/** The admin portal: sign-in with a password and a 2-step code, roles, and the admin API. */
class AdminTest extends TestCase
{
    private const HOST = 'http://admin.statistics.mv';

    private function user(string $role = 'admin', bool $twoFactor = true): User
    {
        $u = User::create(['name' => 'A', 'email' => "$role@example.com", 'password' => 'a long password here', 'role' => $role]);
        if ($twoFactor) {
            $u->forceFill(['two_factor_secret' => (new Google2FA())->generateSecretKey(32), 'two_factor_confirmed_at' => now()])->save();
        }
        return $u;
    }

    /** signed in as if through both steps */
    private function as(User $u): static
    {
        return $this->actingAs($u)->withSession(['admin.2fa' => $u->id]);
    }

    private function api(string $method, string $path, array $body = [])
    {
        return $this->call($method, self::HOST . $path, [], [], [], $this->transformHeadersToServerVars(['Origin' => self::HOST,
            'Content-Type' => 'application/json', 'Accept' => 'application/json']), json_encode($body));
    }

    public function test_sign_in_needs_password_then_code(): void
    {
        $u = $this->user();
        $this->get(self::HOST . '/')->assertRedirect('/login');
        $this->getJson(self::HOST . '/api/admin/reports')->assertStatus(403)->assertJson(['error' => 'forbidden']);
        $this->withoutMiddleware(\Illuminate\Foundation\Http\Middleware\ValidateCsrfToken::class);
        $this->post(self::HOST . '/login', ['email' => $u->email, 'password' => 'wrong password'])->assertRedirect();
        $this->post(self::HOST . '/login', ['email' => $u->email, 'password' => 'a long password here'])->assertRedirect('/two-factor');
        $this->get(self::HOST . '/')->assertRedirect('/login');                               // the password alone is not enough
        $this->post(self::HOST . '/two-factor', ['code' => '000000'])->assertRedirect();
        $this->get(self::HOST . '/')->assertRedirect('/login');
        $code = (new Google2FA())->getCurrentOtp($u->two_factor_secret);
        $this->post(self::HOST . '/two-factor', ['code' => $code])->assertRedirect('/');
        $this->get(self::HOST . '/')->assertOk()->assertSee('id="admin" data-site="https://statistics.mv"', false)
            ->assertHeader('X-Robots-Tag', 'noindex, nofollow');
    }

    public function test_first_sign_in_sets_up_the_app(): void
    {
        $u = $this->user('staff', false);
        $this->withoutMiddleware(\Illuminate\Foundation\Http\Middleware\ValidateCsrfToken::class);
        $this->post(self::HOST . '/login', ['email' => $u->email, 'password' => 'a long password here'])->assertRedirect('/two-factor/setup');
        $this->get(self::HOST . '/two-factor/setup')->assertOk()->assertSee('<svg', false);
        $secret = session('admin.newsecret');
        $this->post(self::HOST . '/two-factor/setup', ['code' => (new Google2FA())->getCurrentOtp($secret)])->assertRedirect('/');
        $this->assertNotNull($u->fresh()->two_factor_confirmed_at);
    }

    public function test_reports_moderation_and_roles(): void
    {
        $r = Report::create(['series_id' => 'TOU.24.003', 'series_name' => 'Tourist Arrivals', 'problem' => 'Looks wrong for March 2025.', 'correct' => '',
            'email' => 'someone@example.com']);
        $staff = $this->user('staff');
        $this->as($staff)->api('GET', '/api/admin/reports')->assertOk()->assertJsonPath('reports.0.email', 'someone@example.com')
            ->assertJsonPath('me.admin', false);
        $this->as($staff)->api('POST', "/api/admin/reports/{$r->id}", ['action' => 'approve'])->assertStatus(403);
        $this->as($staff)->api('POST', "/api/admin/reports/{$r->id}", ['action' => 'status', 'status' => 'Confirmed'])->assertStatus(409);
        $admin = $this->user('admin');
        $this->as($admin)->api('POST', "/api/admin/reports/{$r->id}", ['action' => 'approve'])->assertOk()->assertJsonPath('m', 'approved');
        $this->as($staff)->api('POST', "/api/admin/reports/{$r->id}", ['action' => 'reply', 'text' => 'We are on it.'])->assertOk();
        $this->as($staff)->api('POST', "/api/admin/reports/{$r->id}", ['action' => 'status', 'status' => 'Fixed'])->assertOk()->assertJsonPath('s', 'Fixed');
        $this->getJson("http://localhost/api/reports/{$r->id}")->assertOk()->assertJsonPath('replies.0.text', 'We are on it.');
        $this->withoutMiddleware(\App\Http\Middleware\TrailingSlash::class)->get('http://localhost/series/TOU.24.003/')->assertSee('data-snap', false);
    }

    public function test_changes_must_come_from_the_portal(): void
    {
        $admin = $this->user();
        $this->as($admin)->call('POST', self::HOST . '/api/admin/ideas', [], [], [], $this->transformHeadersToServerVars(['Origin' => 'https://evil.example',
            'Content-Type' => 'application/json']), '{}')->assertStatus(403)->assertJson(['error' => 'origin']);
    }

    public function test_ideas_and_promo(): void
    {
        $admin = $this->user();
        $i = Idea::create(['id' => Idea::newId(), 'kind' => 'Other', 'title' => 'An idea', 'details' => 'Some details about it here.', 'email' => 'v@example.com']);
        $this->as($admin)->api('POST', '/api/admin/ideas', ['op' => 'status', 'id' => $i->id, 'status' => 'Planned', 'note' => 'Next year'])
            ->assertOk()->assertJsonPath('ideas.0.status', 'Planned')->assertJsonPath('ideas.0.email', 'v@example.com');
        $png = base64_encode("\x89PNG\r\n\x1a\n" . str_repeat('x', 20));
        $this->as($admin)->api('POST', '/api/admin/promo', ['op' => 'save', 'ad' => ['sponsor' => 'Shop', 'title' => 'Hi', 'link' => 'https://shop.example/',
            'start' => '2020-01-01'], 'image' => $png])->assertOk()->assertJsonCount(1, 'ads');
        $this->as($admin)->api('POST', '/api/admin/promo', ['op' => 'save', 'ad' => ['sponsor' => 'Shop', 'link' => 'http://shop.example/', 'start' => '2020-01-01'],
            'image' => $png])->assertStatus(400)->assertJson(['field' => 'link']);
        $this->as($admin)->api('POST', '/api/admin/promo', ['op' => 'social', 'social' => ['facebook' => 'https://evil.example/x']])->assertJson(['field' => 'facebook']);
        $this->as($admin)->api('POST', '/api/admin/promo', ['op' => 'social', 'social' => ['facebook' => 'https://www.facebook.com/statsmv']])->assertOk();
        $this->getJson('http://localhost/api/promo')->assertJsonPath('social.facebook', 'https://www.facebook.com/statsmv')->assertJsonCount(1, 'ads');
        $this->as($admin)->api('POST', '/api/admin/promo', ['op' => 'delete', 'id' => Ad::first()->id])->assertOk()->assertJsonCount(0, 'ads');
    }

    public function test_data_imports_need_the_token(): void
    {
        $this->as($this->user())->api('GET', '/api/admin/data')->assertStatus(503);
    }

    public function test_the_test_site_has_no_admin(): void
    {
        config(['stats.test_site' => true]);
        $this->get(self::HOST . '/login')->assertNotFound();
    }

    public function test_admin_address_serves_only_the_portal(): void
    {
        $this->get(self::HOST . '/series/TOU.24.003/')->assertNotFound();
    }
}
