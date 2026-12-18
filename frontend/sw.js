/*
 * MONSTER - Service Worker.
 *
 * Estrategia:
 * - Navegación: red primero y, si falla, página /offline.
 * - Estáticos (CSS, JS, iconos): stale-while-revalidate.
 * - API: siempre red, nunca caché (datos de negocio en caliente).
 * - HTML autenticado: nunca se guarda en caché.
 */
'use strict';

const VERSION = 'monster-20271218c';
const STATIC_CACHE = VERSION + '-static';
const OFFLINE_URL = '/offline';

const PRECACHE = [
  OFFLINE_URL,
  '/favicon.svg',
  '/manifest.webmanifest',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
  '/icons/maskable-512.png',
  '/icons/apple-touch-icon.png',
  '/fonts/bricolage-grotesque-latin.woff2',
  '/fonts/poppins-800-latin.woff2',
];

const STATIC_PATTERN = /\.(?:css|js|mjs|png|jpe?g|gif|svg|webp|ico|woff2?|ttf|otf|webmanifest)$/i;

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(STATIC_CACHE).then(function (cache) {
      return cache.addAll(PRECACHE);
    })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(
        keys
          .filter(function (key) {
            return key.indexOf('monster-') === 0 && key !== STATIC_CACHE;
          })
          .map(function (key) {
            return caches.delete(key);
          })
      );
    }).then(function () {
      return self.clients.claim();
    })
  );
});

self.addEventListener('message', function (event) {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

self.addEventListener('fetch', function (event) {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.indexOf('/api/') === 0) return;
  if (url.pathname.indexOf('/media/') === 0) return;

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(function () {
        return caches.match(OFFLINE_URL);
      })
    );
    return;
  }

  if (!STATIC_PATTERN.test(url.pathname)) return;

  event.respondWith(
    (async function () {
      const cache = await caches.open(STATIC_CACHE);
      const cached = await cache.match(request);
      const network = fetch(request)
        .then(function (response) {
          if (response && response.ok) {
            cache.put(request, response.clone());
          }
          return response;
        })
        .catch(function () {
          return null;
        });
      if (cached) return cached;
      const response = await network;
      return (
        response ||
        new Response('', { status: 504, statusText: 'Sin conexión' })
      );
    })()
  );
});
