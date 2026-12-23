// Avisos en el celular. No guarda nada en caché: la aplicación se sigue pidiendo a la red.
self.addEventListener('push', (e) => {
  const d = e.data ? e.data.json() : {};
  e.waitUntil(self.registration.showNotification(d.titulo || 'CORApp', {
    body: d.texto || '', icon: '/img/icono-192.png', data: { url: d.url || '/index.html' },
  }));
});

self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  e.waitUntil(self.clients.openWindow(e.notification.data.url));
});
