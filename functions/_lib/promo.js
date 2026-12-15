// The home page's sponsored cards and the site's social media links, kept in the REPORTS_KV namespace (no new binding):
//   promo:social      {facebook, x, instagram, linkedin}: https addresses on those sites only ('' hides a link)
//   promo:ads         [{id, sponsor, title, link, start, end, paused, img}] in the order they are shown; img is the
//                     picture's version ('' = none), so its address changes when the picture does
//   promo:img:<id>    the picture (PNG, JPEG or WebP, at most MAX_IMG bytes), its content type in the metadata
//   promo:clicks:<id> clicks counted by /api/promo/go/<id> (approximate: KV counters can miss a click under load)
// Read by /api/promo (public), written by /api/admin/promo (Admins only, behind Cloudflare Access).
export const MAX_ADS = 3;                  // the home page shows at most this many at a time
export const MAX_KEEP = 30;                // campaigns kept in the list, live or not
export const MAX_IMG = 1024 * 1024;
export const SOCIAL = {
  facebook: ['facebook.com', 'www.facebook.com', 'm.facebook.com', 'fb.com'],
  x: ['x.com', 'www.x.com', 'twitter.com', 'www.twitter.com'],
  instagram: ['instagram.com', 'www.instagram.com'],
  linkedin: ['linkedin.com', 'www.linkedin.com'],
};
const DAY = /^\d{4}-\d{2}-\d{2}$/;

const text = (v, max) => {                 // one line of plain text, or null when too long
  const s = String(v == null ? '' : v).replace(/[\u0000-\u001f\u007f<>]/g, ' ').replace(/\s+/g, ' ').trim();
  return s.length > max ? null : s;
};
// an https address with no user name, password or port; hosts limits it to those sites. Returns the address or null.
export function httpsUrl(v, hosts) {
  const s = String(v == null ? '' : v).trim();
  if (!s || s.length > 500) return null;
  let u;
  try { u = new URL(s); } catch (e) { return null; }
  if (u.protocol !== 'https:' || u.username || u.password || u.port) return null;
  if (hosts && !hosts.includes(u.hostname.toLowerCase())) return null;
  return u.toString();
}

export function cleanSocial(b) {           // -> {social} or {error: field}
  const out = {};
  for (const k of Object.keys(SOCIAL)) {
    const v = String((b || {})[k] == null ? '' : b[k]).trim();
    if (!v) { out[k] = ''; continue; }
    const u = httpsUrl(v, SOCIAL[k]);
    if (!u || new URL(u).pathname.length < 2) return {error: k};
    out[k] = u;
  }
  return {social: out};
}

// an advert as typed in the admin portal -> {ad} or {error: field}. id is kept when editing.
export function cleanAd(b, id) {
  b = b || {};
  const sponsor = text(b.sponsor, 60), title = text(b.title, 90);
  if (!sponsor) return {error: 'sponsor'};
  if (title == null) return {error: 'title'};
  const link = httpsUrl(b.link);
  if (!link) return {error: 'link'};
  const start = String(b.start || ''), end = String(b.end || '');
  if (!DAY.test(start) || isNaN(Date.parse(start))) return {error: 'start'};
  if (end && (!DAY.test(end) || isNaN(Date.parse(end)) || end < start)) return {error: 'end'};
  return {ad: {id: /^[a-z0-9]{6,16}$/.test(String(id || '')) ? id : newId(), sponsor, title, link, start, end, paused: !!b.paused, img: ''}};
}
export const newId = () => [...crypto.getRandomValues(new Uint8Array(8))].map(x => (x % 36).toString(36)).join('');

// a picture's type from its first bytes (not from what the browser said): PNG, JPEG or WebP, else ''
export function imageType(u8) {
  if (u8.length > 8 && u8[0] === 0x89 && u8[1] === 0x50 && u8[2] === 0x4e && u8[3] === 0x47) return 'image/png';
  if (u8.length > 3 && u8[0] === 0xff && u8[1] === 0xd8 && u8[2] === 0xff) return 'image/jpeg';
  if (u8.length > 12 && String.fromCharCode(...u8.slice(0, 4)) === 'RIFF' && String.fromCharCode(...u8.slice(8, 12)) === 'WEBP') return 'image/webp';
  return '';
}

// live on a day (YYYY-MM-DD, in the Maldives): not paused, has a picture, and the day is within its dates
export const isLive = (a, day) => !a.paused && !!a.img && a.start <= day && (!a.end || day <= a.end);
export const today = (now = new Date()) => new Date(now.getTime() + 5 * 3600e3).toISOString().slice(0, 10);   // UTC+5

export async function readAll(env) {
  const kv = env.REPORTS_KV;
  if (!kv) return {social: {facebook: '', x: '', instagram: '', linkedin: ''}, ads: []};
  const [s, a] = await Promise.all([kv.get('promo:social', 'json'), kv.get('promo:ads', 'json')]);
  return {social: {facebook: '', x: '', instagram: '', linkedin: '', ...(s || {})}, ads: Array.isArray(a) ? a : []};
}

// what the public site gets: the social links that are set, and up to MAX_ADS live adverts
export function publicView(all, day) {
  const social = Object.fromEntries(Object.entries(all.social).filter(([k, v]) => SOCIAL[k] && v));
  const ads = all.ads.filter(a => isLive(a, day)).slice(0, MAX_ADS)
    .map(a => ({id: a.id, sponsor: a.sponsor, title: a.title, img: `/api/promo/img/${a.id}?v=${a.img}`, go: `/api/promo/go/${a.id}`}));
  return {social, ads};
}

// the public answer is cached at the edge for 5 minutes; an Admin's change drops it in this data centre
export async function forget(request) {
  if (typeof caches === 'undefined') return;
  await caches.default.delete(new Request(new URL('/api/promo', request.url).toString()));
}
