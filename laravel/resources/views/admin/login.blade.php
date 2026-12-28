@extends('admin.layout')
@section('title', 'Sign in')
@section('body')
<h1>Sign in</h1>
<form method="post" action="/login">
@csrf
<label for="email">Email</label>
<input id="email" name="email" type="email" autocomplete="username" required value="{{ old('email') }}" autofocus>
<label for="password">Password</label>
<input id="password" name="password" type="password" autocomplete="current-password" required>
<button type="submit">Next</button>
</form>
@endsection
