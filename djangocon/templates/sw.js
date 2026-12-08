// DjangoCon Europe 2027 service worker: the site keeps working on bad venue Wi-Fi.
// Rendered by views.service_worker; the version changes whenever the CSS or JS does.
//
//   pages   network first, so nobody ever sees stale content while online;
//           the copy is kept, and served when the network fails. The schedule
//           and home page are saved on install, so they work offline even if
//           never opened.
//   /static/ cache first when the name carries a content hash (it can never
//           change); other static files are treated like pages.
//
// Only same-origin GETs are touched; the ticket shop, analytics and anything
// else on another host go straight to the network.
'use strict';

const VERSION = '{{ version }}';
const CACHE = 'djceu27-' + VERSION;
const PRECACHE = {{ pages|safe }}.concat({{ assets|safe }});
const FALLBACK = {{ pages|safe }}[1];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key.startsWith('djceu27-') && key !== CACHE)
            .map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

function networkFirst(request) {
  return fetch(request)
    .then((response) => {
      if (response.ok) {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(request, copy));
      }
      return response;
    })
    .catch(() =>
      caches
        .match(request, { ignoreSearch: true })
        .then((cached) => cached || caches.match(FALLBACK)),
    );
}

function cacheFirst(request) {
  return caches.match(request).then(
    (cached) =>
      cached ||
      fetch(request).then((response) => {
        if (response.ok) {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(request, copy));
        }
        return response;
      }),
  );
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  // ManifestStaticFilesStorage names: project.min.0123456789ab.css
  if (url.pathname.startsWith('/static/') && /\.[0-9a-f]{12}\.\w+$/.test(url.pathname)) {
    event.respondWith(cacheFirst(request));
  } else if (url.pathname.startsWith('/static/') || request.mode === 'navigate') {
    event.respondWith(networkFirst(request));
  }
});
