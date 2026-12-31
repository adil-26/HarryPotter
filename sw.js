const CACHE_NAME = 'hp-reader-v6';

const CORE_ASSETS = [
  './',
  './index.html',
  './styles/book.css',
  './dist/reader.js',
  './data/book1.json',
  './manifest.webmanifest',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './assets/cover.jpg',
  './assets/book1_cover.jpg',
  './assets/sketch0_kitchen_owl.jpg',
  './assets/sketch1_cat_map.jpg',
  './assets/sketch1b_wizards_owls.jpg',
  './assets/sketch1c_violet_hug.jpg',
  './assets/sketch2_bujhao.jpg',
  './assets/sketch2b_lemon_drop.jpg',
  './assets/sketch3_hagrid_bike.jpg',
  './assets/sketch4_doorstep.jpg',
  './assets/ch2_s1_presents.jpg',
  './assets/ch2_s2_mrs_figg.jpg',
  './assets/ch2_s3_snake_escape.jpg',
];

for (let i = 1; i <= 17; i++) {
  CORE_ASSETS.push(`./assets/ch${i}_art.jpg`);
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(CORE_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  event.respondWith(
    caches.match(event.request).then((cached) => {
      if (cached) return cached;
      return fetch(event.request).then((resp) => {
        if (resp && resp.status === 200 && resp.type === 'basic') {
          const clone = resp.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
        }
        return resp;
      });
    })
  );
});
