// Service worker: keeps the app shell on the phone, so the site opens
// (and shows saved plans) even without internet. API calls always go to the network.
const CACHE = "tropa-shell-v4"; // bump the number after changing shell files
// Map library from the CDN: cached too, so saved plans show a map offline
// (map tiles themselves are cached by the browser as you look at them)
const CDN_PREFIX = "https://unpkg.com/maplibre-gl@";
const SHELL = [
  "/", "/index.html", "/style.css", "/app.js", "/manifest.webmanifest",
  "/demo_plan_rome.ru.json", "/demo_plan_rome.en.json", "/demo_plan_rome.he.json", "/icons/icon-192.png", "/icons/icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  // Drop shells of older versions
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET") return;
  const isShell = url.origin === location.origin && SHELL.includes(url.pathname);
  const isMapLib = event.request.url.startsWith(CDN_PREFIX);
  // Everything else (/plan, /health, map tiles) goes straight to the network
  if (!isShell && !isMapLib) return;
  // Network first: fresh code when online, cached copy when offline
  event.respondWith(
    fetch(event.request)
      .then((resp) => {
        const copy = resp.clone();
        caches.open(CACHE).then((c) => c.put(event.request, copy));
        return resp;
      })
      .catch(() => caches.match(event.request))
  );
});
