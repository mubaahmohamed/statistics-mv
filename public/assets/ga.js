// Google Analytics 4 (the Google tag): the measurement ID comes from <meta name="ga-id"> (GA_MEASUREMENT_ID when the
// pages are made). gtag.js itself is loaded from www.googletagmanager.com by a script tag next to that meta.
(() => {
  const m = document.querySelector('meta[name="ga-id"]');
  if (!m || !m.content) return;
  window.dataLayer = window.dataLayer || [];
  window.gtag = function () { window.dataLayer.push(arguments); };
  window.gtag('js', new Date());
  window.gtag('config', m.content);
})();
