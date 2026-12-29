<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Models\User;
use App\Mail\SignInCode;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Mail;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\Str;

/**
 * Signing in to the admin portal: email and password, then a 6-digit code emailed to the account (sent through the
 * MAIL_* settings, e.g. a Gmail account). Accounts are made with php artisan admin:user.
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
        $problem = $this->sendCode($user);
        return redirect('/two-factor')->with($problem ? 'error' : 'notice', $problem ?? 'We emailed you a code.');
    }

    private function pending(Request $request): ?User
    {
        $id = $request->session()->get('admin.pending');
        return $id ? User::find($id) : null;
    }

    /** where the code goes, partly hidden: m•••@gmail.com */
    private function masked(string $email): string
    {
        [$name, $domain] = array_pad(explode('@', $email, 2), 2, '');
        return mb_substr($name, 0, 1) . '•••@' . $domain;
    }

    private function mailReady(): bool
    {
        $mailer = (string) config('mail.default');
        return $mailer !== 'log' && ($mailer !== 'smtp' || (string) config('mail.mailers.smtp.username') !== '');
    }

    /**
     * Emails a new 6-digit code to the account. It is kept only as a keyed hash, works once, for 10 minutes and for
     * 5 tries. At most one email a minute and five an hour per account. Returns a message for the page, or null.
     */
    private function sendCode(User $user): ?string
    {
        if (! $this->mailReady()) {
            return 'Sign-in codes cannot be emailed yet: the site\'s mail settings are missing (see laravel/HOSTINGER.md).';
        }
        $minute = "admin-mail-min:{$user->id}";
        $hour = "admin-mail-hour:{$user->id}";
        if (RateLimiter::tooManyAttempts($minute, 1)) {
            return 'A code was emailed a moment ago. Use it, or wait ' . RateLimiter::availableIn($minute) . ' seconds for a new one.';
        }
        if (RateLimiter::tooManyAttempts($hour, 5)) {
            return 'Too many codes were sent. Wait ' . ceil(RateLimiter::availableIn($hour) / 60) . ' minutes and try again.';
        }
        $code = str_pad((string) random_int(0, 999999), 6, '0', STR_PAD_LEFT);
        try {
            Mail::to($user->email)->send(new SignInCode($code));
        } catch (\Throwable $e) {
            report($e);                                              // the message never holds the code
            return 'The code could not be emailed. Try again in a minute; if it keeps failing, check the mail settings.';
        }
        RateLimiter::hit($minute, 60);
        RateLimiter::hit($hour, 3600);
        Cache::put("admin-mailcode:{$user->id}", ['h' => $this->hash($code), 'tries' => 0], 600);
        return null;
    }

    private function hash(string $code): string
    {
        return hash_hmac('sha256', $code, (string) config('app.key'));
    }

    public function showCode(Request $request)
    {
        $user = $this->pending($request);
        if (! $user) {
            return redirect('/login');
        }
        return view('admin.code', ['error' => session('error'), 'notice' => session('notice'), 'to' => $this->masked($user->email)]);
    }

    public function code(Request $request)
    {
        $user = $this->pending($request);
        if (! $user) {
            return redirect('/login');
        }
        $key = 'admin-code:' . $user->id . '|' . $request->ip();
        if (RateLimiter::tooManyAttempts($key, self::TRIES)) {
            return back()->with('error', 'Too many tries. Wait ' . RateLimiter::availableIn($key) . ' seconds and try again.');
        }
        $store = "admin-mailcode:{$user->id}";
        $saved = Cache::get($store);
        if (! is_array($saved)) {
            return back()->with('error', 'No code is waiting, or it has run out. Send a new code.');
        }
        $code = preg_replace('/\s+/', '', (string) $request->input('code'));
        if (! preg_match('/^\d{6}$/', $code) || ! hash_equals($saved['h'], $this->hash($code))) {
            RateLimiter::hit($key, 60);
            if (++$saved['tries'] >= self::TRIES) {
                Cache::forget($store);
                return back()->with('error', 'That code is not right, and it has now stopped working. Send a new code.');
            }
            Cache::put($store, $saved, 600);
            return back()->with('error', 'That code is not right. Use the newest code we emailed.');
        }
        Cache::forget($store);                                       // a code works once
        RateLimiter::clear($key);
        return $this->signIn($request, $user);
    }

    public function resend(Request $request)
    {
        $user = $this->pending($request);
        if (! $user) {
            return redirect('/login');
        }
        $problem = $this->sendCode($user);
        return $problem ? back()->with('error', $problem) : back()->with('notice', 'A new code is on its way.');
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
