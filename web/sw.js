// Minimal service worker — present only so the pages are installable as a PWA
// (which grants more reliable autoplay + a home-screen launcher on the phone).
// There is no offline caching: the app needs a live connection anyway, so we
// simply let the browser handle all requests normally.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => { /* network passthrough (default) */ });
