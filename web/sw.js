// Never cache snapshots or commands. Refresh the interface on version changes.
const cacheName = "pulse-shell-v2";
const assets = [
  "/",
  "/app.js",
  "/theme.css",
  "/rig.svg",
  "/192.png",
  "/512.png",
  "/manifest.webmanifest",
];
self.addEventListener("install", (e) =>
  e.waitUntil(caches.open(cacheName).then((c) => c.addAll(assets))),
);
self.addEventListener("activate", (e) =>
  e.waitUntil(
    caches
      .keys()
      .then((names) =>
        Promise.all(
          names
            .filter((n) => n.startsWith("pulse-shell-") && n !== cacheName)
            .map((n) => caches.delete(n)),
        ),
      ),
  ),
);
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (
    url.origin === location.origin &&
    e.request.method === "GET" &&
    assets.includes(url.pathname)
  )
    e.respondWith(
      caches
        .open(cacheName)
        .then((c) => c.match(e.request))
        .then((r) => r || fetch(e.request)),
    );
});
