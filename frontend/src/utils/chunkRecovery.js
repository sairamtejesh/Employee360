const RECOVERY_KEY = "myhubChunkRecovery";
const RECOVERY_WINDOW_MS = 30_000;

export function isChunkLoadError(error) {
  const message = String(error?.message || error || "");
  return /dynamically imported module|loading chunk|chunkloaderror|importing a module script failed|failed to fetch/i.test(message);
}

export function recoverFromChunkError() {
  let lastRecovery = 0;
  try {
    lastRecovery = Number(sessionStorage.getItem(RECOVERY_KEY) || 0);
  } catch {
    // Storage can be unavailable in strict privacy modes.
  }
  if (Date.now() - lastRecovery < RECOVERY_WINDOW_MS) return false;
  try {
    sessionStorage.setItem(RECOVERY_KEY, String(Date.now()));
  } catch {
    // Reload recovery still works without the loop guard in this rare mode.
  }
  window.location.reload();
  return true;
}

export function clearChunkRecoveryAfterStableLoad() {
  window.setTimeout(() => {
    try {
      sessionStorage.removeItem(RECOVERY_KEY);
    } catch {
      // Nothing to clear when storage is unavailable.
    }
  }, RECOVERY_WINDOW_MS);
}
