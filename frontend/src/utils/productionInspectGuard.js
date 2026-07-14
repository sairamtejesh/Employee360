const blockedKeys = new Set(["F12"]);

function shouldBlockShortcut(event) {
  const key = event.key?.toLowerCase();
  return (
    blockedKeys.has(event.key) ||
    (event.ctrlKey && event.shiftKey && ["i", "j", "c"].includes(key)) ||
    (event.metaKey && event.altKey && ["i", "j", "c"].includes(key)) ||
    (event.ctrlKey && key === "u") ||
    (event.metaKey && key === "u")
  );
}

export function enableProductionInspectGuard() {
  if (!import.meta.env.PROD) {
    return;
  }

  document.addEventListener(
    "contextmenu",
    (event) => {
      event.preventDefault();
    },
    { capture: true }
  );

  document.addEventListener(
    "keydown",
    (event) => {
      if (shouldBlockShortcut(event)) {
        event.preventDefault();
        event.stopPropagation();
      }
    },
    { capture: true }
  );
}
