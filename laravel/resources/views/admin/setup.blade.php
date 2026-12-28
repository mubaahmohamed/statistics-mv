@extends('admin.layout')
@section('title', 'Set up 2-step verification')
@section('body')
<h1>Set up 2-step verification</h1>
<p>Your account needs a code from an authenticator app (such as Google Authenticator, Microsoft Authenticator or 1Password) each time you sign in.
Scan this code with the app, then type the 6-digit code it shows.</p>
<div class="aqr">{!! $qr !!}</div>
<p class="asm">Can't scan it? Enter this key in the app instead:<br><span class="akey">{{ $secret }}</span></p>
<form method="post" action="/two-factor/setup">
@csrf
<label for="code">Code from the app</label>
<input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9 ]{6,7}" maxlength="7" required autofocus>
<button type="submit">Turn on and sign in</button>
</form>
@endsection
