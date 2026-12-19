// The admin portal has its own address: admin.statistics.mv (ADMIN_HOST). Cloudflare Access protects that whole
// hostname. This runs only for the paths in public/_routes.json, so the public site's pages and files are served
// without it.
//   admin.statistics.mv/            the admin portal (the page built at /admin/)
//   admin.statistics.mv/admin/      -> admin.statistics.mv/
//   statistics.mv/admin...          -> admin.statistics.mv/... (301)
//   statistics.mv/api/admin/...     404: the admin API answers only on the admin address
//   test.statistics.mv (TEST_HOST)  the test copy of the site: no admin portal or admin API (404), never indexed
// Any other host (the *.pages.dev addresses, local tests) is left as it is.
const host = (v, d) => String(v || d).toLowerCase().replace(/^https?:\/\//, '').replace(/\/.*$/, '');
const notFound = () => new Response(JSON.stringify({error: 'not_found'}), {status: 404, headers: {'Content-Type': 'application/json; charset=utf-8'}});
const isAdminPath = p => p === '/admin' || p.startsWith('/admin/') || p === '/api/admin' || p.startsWith('/api/admin/');

export async function onRequest(ctx) {
  const {request, env, next} = ctx;
  const url = new URL(request.url), h = url.hostname.toLowerCase(), p = url.pathname;
  const admin = host(env.ADMIN_HOST, 'admin.statistics.mv'), site = host(env.PUBLIC_HOST, 'statistics.mv');

  if (h === host(env.TEST_HOST, 'test.statistics.mv')) {
    const out = isAdminPath(p) ? notFound() : await next();
    const res = new Response(out.body, out);
    res.headers.set('X-Robots-Tag', 'noindex, nofollow');
    return res;
  }

  if (h === admin) {
    if (p === '/admin' || p === '/admin/' || p === '/admin/index.html') return Response.redirect(`${url.origin}/${url.search}`, 301);
    const res = p === '/' ? await env.ASSETS.fetch(new Request(new URL('/admin/', url), request)) : await next();
    const out = new Response(res.body, res);
    out.headers.set('X-Robots-Tag', 'noindex, nofollow');
    if (p === '/') out.headers.set('Cache-Control', 'no-store');
    return out;
  }
  if (h === site || h === 'www.' + site) {
    if (p === '/admin' || p.startsWith('/admin/'))
      return Response.redirect(`https://${admin}${p === '/admin' || p === '/admin/' || p === '/admin/index.html' ? '/' : p}${url.search}`, 301);
    if (p === '/api/admin' || p.startsWith('/api/admin/')) return notFound();
  }
  return next();
}
