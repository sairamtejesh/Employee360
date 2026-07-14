import api from "../api/client.js";

const SERVICE_WORKER_URL = "/sw.js";

function urlBase64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = window.atob(base64);
  return Uint8Array.from([...rawData].map((char) => char.charCodeAt(0)));
}

export function pushAlertsSupported() {
  return (
    typeof window !== "undefined" &&
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    "Notification" in window &&
    window.isSecureContext
  );
}

export function currentNotificationPermission() {
  if (!pushAlertsSupported()) return "unsupported";
  return window.Notification.permission;
}

export async function registerPushServiceWorker() {
  if (!pushAlertsSupported()) return null;
  const registration = await navigator.serviceWorker.register(SERVICE_WORKER_URL);
  await registration.update().catch(() => {});
  return navigator.serviceWorker.ready;
}

async function saveSubscription(role, subscription) {
  const prefix = role === "ADMIN" ? "/admin" : "/employee";
  await api.post(`${prefix}/push/subscriptions/`, subscription.toJSON());
}

export async function syncPushSubscription(role = "EMPLOYEE") {
  if (!pushAlertsSupported()) return { enabled: false, reason: "unsupported" };
  if (window.Notification.permission !== "granted") return { enabled: false, reason: window.Notification.permission };

  const prefix = role === "ADMIN" ? "/admin" : "/employee";
  const keyResponse = await api.get(`${prefix}/push/public-key/`);
  const publicKey = keyResponse.data?.public_key;
  if (!keyResponse.data?.enabled || !publicKey) return { enabled: false, reason: "not_configured" };

  const registration = await registerPushServiceWorker();
  let subscription = await registration.pushManager.getSubscription();
  if (!subscription) {
    subscription = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(publicKey),
    });
  }

  try {
    await saveSubscription(role, subscription);
  } catch (err) {
    await subscription.unsubscribe().catch(() => {});
    const refreshedSubscription = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(publicKey),
    });
    await saveSubscription(role, refreshedSubscription);
  }

  return { enabled: true };
}

export async function enablePushAlerts(role = "EMPLOYEE") {
  if (!pushAlertsSupported()) return { enabled: false, reason: "unsupported" };

  const permission = window.Notification.permission === "granted"
    ? "granted"
    : await window.Notification.requestPermission();
  if (permission !== "granted") return { enabled: false, reason: permission };

  return syncPushSubscription(role);
}
