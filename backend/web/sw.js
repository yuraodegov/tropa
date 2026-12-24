// Service worker: keeps the app shell on the phone, so the site opens
// (and shows saved plans) even without internet. API calls always go to the network.
const CACHE = "tropa-shell-v16"; // bump the number after changing shell files
// Offline maps live in their own caches "tropa-map-<plan id>" (filled by app.js);
// they survive app updates and are removed only by the user or the 10-map limit.
// The map reads them itself (the "tropa://" handler in app.js).
const MAP_CACHE_PREFIX = "tropa-map-";
// Map library from the CDN: cached too, so saved plans show a map offline
const CDN_PREFIX = "https://unpkg.com/maplibre-gl@";
const SHELL = [
  "/", "/index.html", "/style.css", "/app.js", "/guide.js", "/manifest.webmanifest",
  "/icons/icon-192.png", "/icons/icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  // Drop shells of older versions, keep downloaded maps
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((k) => k !== CACHE && !k.startsWith(MAP_CACHE_PREFIX)).map((k) => caches.delete(k)),
    )),
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET") return;
  const isShell = url.origin === location.origin && SHELL.includes(url.pathname);
  const isMapLib = event.request.url.startsWith(CDN_PREFIX);
  // Guide pictures: kept after the first look, so the guide opens offline too
  const isGuide = url.origin === location.origin && url.pathname.startsWith("/guide/");
  // Everything else (/plan, /search-place, /map-proxy) goes straight to the network
  if (!isShell && !isMapLib && !isGuide) return;
  // Network first: fresh code when online, cached copy when offline
  event.respondWith(
    fetch(event.request)
      .then((resp) => {
        if (resp.ok || resp.type === "opaque") {
          const copy = resp.clone();
          caches.open(CACHE).then((c) => c.put(event.request, copy));
        }
        return resp;
      })
      .catch(() => caches.match(event.request))
  );
});
