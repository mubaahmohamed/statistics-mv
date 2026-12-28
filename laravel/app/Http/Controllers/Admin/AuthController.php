<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Models\User;
use BaconQrCode\Renderer\Image\SvgImageBackEnd;
use BaconQrCode\Renderer\ImageRenderer;
use BaconQrCode\Renderer\RendererStyle\RendererStyle;
use BaconQrCode\Writer;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\Str;
use PragmaRX\Google2FA\Google2FA;

/**
 * Signing in to the admin portal: email and password, then a 6-digit code from an authenticator app. The first time,
 * the account sets up its app (a QR code) and confirms it with a code. Accounts are made with php artisan admin:user.
 * Five wrong tries in a row from one address and one account wait a minute.
 */
class AuthController extends Controller
{
    private const TRIES = 5;

    private function key(Request $request, string $what): string
    {
        return "admin-$what:" . Str::lower((string) ($request->input('email') ?? $request->session()->get('admin.pending'))) . '|' . $request->ip();
    }

    public function showLogin(Request $request)
    {
        return view('admin.login', ['error' => session('error')]);
    }

    public function login(Request $request)
    {
        $key = $this->key($request, 'login');
        $cred = ['email' => Str::lower(trim((string) $request->input('email'))), 'password' => (string) $request->input('password')];
        $account = 'admin-account:' . sha1($cred['email']);           // from any address: 20 wrong tries an hour
        foreach ([[$key, self::TRIES], [$account, 20]] as [$k, $n]) {
            if (RateLimiter::tooManyAttempts($k, $n)) {
                return back()->with('error', 'Too many tries. Wait ' . RateLimiter::availableIn($k) . ' seconds and try again.');
            }
        }
        if ($cred['email'] === '' || $cred['password'] === '' || ! Auth::validate($cred)) {
            RateLimiter::hit($key, 60);
            RateLimiter::hit($account, 3600);
            return back()->withInput($request->only('email'))->with('error', 'The email or password is not right.');
        }
        RateLimiter::clear($key);
        $user = User::where('email', $cred['email'])->first();
        $request->session()->regenerate();
        $request->session()->put('admin.pending', $user->id);       // the password is right; the code is still needed
        return redirect($user->two_factor_confirmed_at ? '/two-factor' : '/two-factor/setup');
    }

    private function pending(Request $request): ?User
    {
        $id = $request->session()->get('admin.pending');
        return $id ? User::find($id) : null;
    }

    public function showCode(Request $request)
    {
        $user = $this->pending($request);
        if (! $user) {
            return redirect('/login');
        }
        if (! $user->two_factor_confirmed_at) {
            return redirect('/two-factor/setup');
        }
        return view('admin.code', ['error' => session('error')]);
    }

    /** a code is right once: the same code can't be used twice (replay) */
    private function codeOk(User $user, string $secret, string $code): bool
    {
        $code = preg_replace('/\s+/', '', $code);
        if (! preg_match('/^\d{6}$/', $code)) {
            return false;
        }
        $g = new Google2FA();
        $last = Cache::get("admin-2fa-ts:{$user->id}");
        $ts = $g->verifyKeyNewer($secret, $code, $last, 1);
        if ($ts === false) {
            return false;
        }
        Cache::put("admin-2fa-ts:{$user->id}", $ts === true ? $g->getTimestamp() : $ts, 300);
        return true;
    }

    public function code(Request $request)
    {
        $user = $this->pending($request);
        if (! $user || ! $user->two_factor_confirmed_at) {
            return redirect('/login');
        }
        $key = 'admin-code:' . $user->id . '|' . $request->ip();
        if (RateLimiter::tooManyAttempts($key, self::TRIES)) {
            return back()->with('error', 'Too many tries. Wait ' . RateLimiter::availableIn($key) . ' seconds and try again.');
        }
        if (! $this->codeOk($user, (string) $user->two_factor_secret, (string) $request->input('code'))) {
            RateLimiter::hit($key, 60);
            return back()->with('error', 'That code is not right. Use the newest code in your authenticator app.');
        }
        RateLimiter::clear($key);
        return $this->signIn($request, $user);
    }

    public function showSetup(Request $request)
    {
        $user = $this->pending($request);
        if (! $user) {
            return redirect('/login');
        }
        if ($user->two_factor_confirmed_at) {
            return redirect('/two-factor');
        }
        $secret = $request->session()->get('admin.newsecret') ?: (new Google2FA())->generateSecretKey(32);
        $request->session()->put('admin.newsecret', $secret);
        $uri = (new Google2FA())->getQRCodeUrl('statistics.mv admin', $user->email, $secret);
        $svg = (new Writer(new ImageRenderer(new RendererStyle(200, 1), new SvgImageBackEnd())))->writeString($uri);
        return view('admin.setup', ['error' => session('error'), 'qr' => $svg, 'secret' => trim(chunk_split($secret, 4, ' '))]);
    }

    public function setup(Request $request)
    {
        $user = $this->pending($request);
        $secret = (string) $request->session()->get('admin.newsecret');
        if (! $user || $secret === '' || $user->two_factor_confirmed_at) {
            return redirect('/login');
        }
        $key = 'admin-code:' . $user->id . '|' . $request->ip();
        if (RateLimiter::tooManyAttempts($key, self::TRIES)) {
            return back()->with('error', 'Too many tries. Wait ' . RateLimiter::availableIn($key) . ' seconds and try again.');
        }
        if (! $this->codeOk($user, $secret, (string) $request->input('code'))) {
            RateLimiter::hit($key, 60);
            return back()->with('error', 'That code is not right. Check the app was set up with this page\'s code, then try the newest code.');
        }
        RateLimiter::clear($key);
        $user->forceFill(['two_factor_secret' => $secret, 'two_factor_confirmed_at' => now()])->save();
        $request->session()->forget('admin.newsecret');
        return $this->signIn($request, $user);
    }

    private function signIn(Request $request, User $user)
    {
        Auth::login($user);
        $request->session()->regenerate();
        $request->session()->forget('admin.pending');
        $request->session()->put('admin.2fa', $user->id);
        return redirect()->intended('/');
    }

    public function logout(Request $request)
    {
        if ($request->headers->get('Origin') !== $request->getSchemeAndHttpHost()) {
            return response()->json(['error' => 'origin'], 403);
        }
        Auth::logout();
        $request->session()->invalidate();
        $request->session()->regenerateToken();
        return redirect('/login');
    }
}
