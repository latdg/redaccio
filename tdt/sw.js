// La TdG Channels — service worker (19.12.2026).
// Només desa la pàgina de la sala i les icones perquè l'app s'obri encara que la xarxa vagi lenta.
// Els senyals, les llistes (tv.json, mon.json, radio.json, epg.json…) i els logos van sempre per la xarxa:
// el directe ha de ser en temps real i les llistes s'actualitzen cada dia.
const CAU = "tdg-channels-v1";
const BASE = ["./", "./manifest.webmanifest", "./icona-192.png", "./icona-512.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CAU).then(c => c.addAll(BASE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n !== CAU).map(n => caches.delete(n)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET" || req.mode !== "navigate") return;   // tot el que no és obrir la pàgina: xarxa, sense tocar-hi
  e.respondWith(
    fetch(req).then(r => {
      if (r.ok) { const copia = r.clone(); caches.open(CAU).then(c => c.put("./", copia)); }
      return r;
    }).catch(() => caches.match("./"))
  );
});
