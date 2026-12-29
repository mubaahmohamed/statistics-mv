@extends('admin.layout')
@section('title', '2-step verification')
@section('body')
<h1>2-step verification</h1>
<p>We email a 6-digit code to <strong>{{ $to }}</strong> each time you sign in. Type it here. It works for 10 minutes.</p>
@if (!empty($notice))<p class="asm" role="status">{{ $notice }}</p>@endif
<form method="post" action="/two-factor">
@csrf
<label for="code">Code</label>
<input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9 ]{6,7}" maxlength="7" required autofocus>
<button type="submit">Sign in</button>
</form>
<form method="post" action="/two-factor/resend">@csrf<button type="submit" class="asm" style="background:none;color:inherit;padding:0;text-decoration:underline">Send a new code</button></form>
<form method="post" action="/logout">@csrf<button type="submit" class="asm" style="background:none;color:inherit;padding:0;text-decoration:underline">Use another account</button></form>
@endsection
