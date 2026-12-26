// Velvet Onion service worker: caches ONLY the static portal shell.
// API calls, the desktop websocket and noVNC assets are never cached, so a
// cached shell can never serve stale workspace state or credentials.
const CACHE = "velvet-shell-v0.5.0";
const SHELL = [
  "/",
  "/index.html",
  "/app.css",
  "/app.js",
  "/favorites.js",
  "/passkey-ui.js",
  "/i18n.js",
  "/manifest.webmanifest",
  "/icon.svg",
];

self.addEventListener("install", event => {
  event.waitUntil(
    caches.open(CACHE)
      .then(cache => cache.addAll(SHELL))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(key => key !== CACHE).map(key => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", event => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  // Never intercept live workspace traffic.
  if (url.pathname.startsWith("/api/") || url.pathname === "/socket" ||
      url.pathname === "/guest-socket" || url.pathname.startsWith("/novnc/")) {
    return;
  }
  if (request.mode === "navigate") {
    // Network first so updates land immediately; cached shell when offline.
    event.respondWith(
      fetch(request).catch(() => caches.match("/index.html")),
    );
    return;
  }
  if (SHELL.includes(url.pathname)) {
    event.respondWith(
      caches.match(request).then(cached => {
        const refresh = fetch(request).then(response => {
          if (response.ok) {
            const copy = response.clone();
            void caches.open(CACHE).then(cache => cache.put(request, copy));
          }
          return response;
        }).catch(() => cached);
        return cached ?? refresh;
      }),
    );
  }
});
