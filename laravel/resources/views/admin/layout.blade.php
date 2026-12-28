<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>@yield('title') – statistics.mv admin</title>
<link rel="stylesheet" href="/assets/site.css">
<style>
.alog{max-width:26rem;margin:4rem auto;padding:1.5rem 1.75rem;border:1px solid var(--line,#ddd);border-radius:12px;background:var(--card,#fff)}
.alog h1{font-size:1.4rem;margin:0 0 1rem}.alog label{display:block;margin:.9rem 0 .3rem;font-weight:600}
.alog input{width:100%;box-sizing:border-box;padding:.6rem .7rem;font:inherit;border:1px solid var(--line,#bbb);border-radius:8px}
.alog button{margin-top:1.2rem;padding:.6rem 1.2rem;font:inherit;font-weight:600;border:0;border-radius:8px;background:var(--accent,#0b5);color:#fff;cursor:pointer}
.aerr{color:#b00020;margin:.8rem 0 0}.aqr{display:flex;justify-content:center;margin:1rem 0;background:#fff;padding:.5rem;border-radius:8px}
.akey{font-family:monospace;font-size:1.05rem;word-break:break-all}.asm{font-size:.9rem;opacity:.85}
</style>
</head>
<body>
<main class="alog">
<p class="asm"><a href="{{ \App\Stats\Site::SITE_URL }}/">statistics.mv</a> · Admin portal</p>
@yield('body')
@if (!empty($error))<p class="aerr" role="alert">{{ $error }}</p>@endif
</main>
</body>
</html>
