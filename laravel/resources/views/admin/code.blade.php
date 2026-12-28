@extends('admin.layout')
@section('title', '2-step verification')
@section('body')
<h1>2-step verification</h1>
<p>Type the 6-digit code from your authenticator app.</p>
<form method="post" action="/two-factor">
@csrf
<label for="code">Code</label>
<input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9 ]{6,7}" maxlength="7" required autofocus>
<button type="submit">Sign in</button>
</form>
<form method="post" action="/logout">@csrf<button type="submit" class="asm" style="background:none;color:inherit;padding:0;text-decoration:underline">Use another account</button></form>
@endsection
