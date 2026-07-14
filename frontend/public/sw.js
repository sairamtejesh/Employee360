self.addEventListener("install", (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", () => {
  // This worker is for push notifications only. Let the browser/network handle app and API requests.
});

self.addEventListener("push", (event) => {
  let payload = {};
  if (event.data) {
    try {
      payload = event.data.json();
    } catch {
      payload = { body: event.data.text() };
    }
  }

  const title = payload.title || "MyHub";
  const targetUrl = payload.url || "/employee/notifications";
  const options = {
    body: payload.body || "You have a new task update.",
    tag: payload.tag || "myhub-alert",
    badge: "/myhub-logo.png",
    icon: "/myhub-logo.png",
    image: payload.image,
    data: {
      url: targetUrl,
      notification_id: payload.notification_id || "",
      task_id: payload.task_id || "",
      leave_request_id: payload.leave_request_id || "",
      received_at: Date.now(),
    },
    requireInteraction: true,
    renotify: true,
    silent: false,
    timestamp: payload.timestamp || Date.now(),
    vibrate: [260, 120, 260, 120, 520],
    actions: payload.actions || [
      { action: "open", title: payload.leave_request_id ? "View Request" : "Open" },
      { action: "dismiss", title: "Dismiss" }
    ]
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclose", () => {});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  if (event.action === "dismiss") return;
  const targetUrl = new URL(event.notification.data?.url || "/employee/notifications", self.location.origin).href;

  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      const existingClient = clients.find((client) => client.url.startsWith(self.location.origin));
      if (existingClient) {
        return existingClient.focus().then((client) => client.navigate(targetUrl));
      }
      return self.clients.openWindow(targetUrl);
    })
  );
});
