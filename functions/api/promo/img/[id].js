// GET /api/promo/img/<id>?v=<version>: a sponsored card's picture, from KV (functions/_lib/promo.js). The address
// changes with each new picture, so it can be cached for a year.
export async function onRequestGet(ctx) {
  const {env, params} = ctx;
  const id = String(params.id || '');
  if (!/^[a-z0-9]{6,16}$/.test(id) || !env.REPORTS_KV) return new Response('Not found', {status: 404});
  const {value, metadata} = await env.REPORTS_KV.getWithMetadata(`promo:img:${id}`, 'arrayBuffer');
  const type = metadata && metadata.type;
  if (!value || !/^image\/(png|jpeg|webp)$/.test(type || '')) return new Response('Not found', {status: 404});
  return new Response(value, {headers: {'Content-Type': type, 'Cache-Control': 'public, max-age=31536000, immutable',
    'Content-Security-Policy': "default-src 'none'", 'X-Content-Type-Options': 'nosniff'}});
}
