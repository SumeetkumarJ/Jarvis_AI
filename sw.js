const CACHE_NAME = 'jarvis-ai-v1.0';
const urlsToCache = [
    '/',
    '/static/css/style.css',
    '/static/js/jarvis.js',
    '/static/images/jarvis-logo.svg',
    '/chat/',
    '/api/response/'
];

self.addEventListener('install', event => {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then(cache => cache.addAll(urlsToCache))
    );
});

self.addEventListener('fetch', event => {
    event.respondWith(
        caches.match(event.request)
            .then(response => response || fetch(event.request))
    );
});