import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";

const SweetAlertContext = createContext(null);

const toneConfig = {
  success: { icon: CheckCircle2, className: "text-brand bg-emerald-50", sound: [784, 988] },
  error: { icon: XCircle, className: "text-accent bg-red-50", sound: [220, 175] },
  warning: { icon: AlertTriangle, className: "text-accent bg-red-50", sound: [880, 660, 880] },
  info: { icon: Info, className: "text-brand bg-emerald-50", sound: [523, 659] },
};

function playAlertTone(type = "info") {
  try {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) return;
    const context = new AudioContext();
    const frequencies = toneConfig[type]?.sound || toneConfig.info.sound;
    frequencies.forEach((frequency, index) => {
      const start = context.currentTime + index * 0.18;
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = "sine";
      oscillator.frequency.setValueAtTime(frequency, start);
      gain.gain.setValueAtTime(0.0001, start);
      gain.gain.exponentialRampToValueAtTime(0.16, start + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.16);
      oscillator.connect(gain);
      gain.connect(context.destination);
      oscillator.start(start);
      oscillator.stop(start + 0.18);
    });
    window.setTimeout(() => context.close(), frequencies.length * 220 + 250);
  } catch {
    // Browsers may block sound until the user interacts with the page.
  }
}

export function SweetAlertProvider({ children }) {
  const [alert, setAlert] = useState(null);
  const [inputValue, setInputValue] = useState("");

  const close = useCallback((result = false) => {
    setAlert((current) => {
      current?.resolve?.(current?.prompt && result ? inputValue : result);
      return null;
    });
    setInputValue("");
  }, [inputValue]);

  const show = useCallback((options) => new Promise((resolve) => {
    const type = options.type || "info";
    playAlertTone(type);
    setInputValue(options.defaultValue || "");
    setAlert({ ...options, type, resolve });
    if (!options.confirm && options.timer !== false) {
      window.setTimeout(() => close(true), options.timer || 2200);
    }
  }), [close]);

  const api = useMemo(() => ({
    success: (title, text) => show({ type: "success", title, text }),
    error: (title, text) => show({ type: "error", title, text, timer: 3200 }),
    info: (title, text) => show({ type: "info", title, text }),
    confirm: (title, text, confirmText = "Yes, continue") => show({
      type: "warning",
      title,
      text,
      confirm: true,
      confirmText,
      cancelText: "Cancel",
      timer: false,
    }),
    prompt: (title, text, defaultValue = "", confirmText = "Continue") => show({
      type: "info",
      title,
      text,
      prompt: true,
      confirm: true,
      defaultValue,
      confirmText,
      cancelText: "Cancel",
      timer: false,
    }),
  }), [show]);

  const Icon = toneConfig[alert?.type]?.icon || Info;
  const iconClass = toneConfig[alert?.type]?.className || toneConfig.info.className;

  return (
    <SweetAlertContext.Provider value={api}>
      {children}
      {alert && (
        <div className="sweet-alert-backdrop" role="dialog" aria-modal="true">
          <div className="sweet-alert-card">
            <div className={`sweet-alert-icon ${iconClass}`}>
              <Icon size={34} />
            </div>
            <h2 className="sweet-alert-title">{alert.title}</h2>
            {alert.text && <p className="sweet-alert-text">{alert.text}</p>}
            {alert.prompt && (
              <input
                className="field mt-4"
                autoFocus
                value={inputValue}
                onChange={(event) => setInputValue(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") close(true);
                  if (event.key === "Escape") close(false);
                }}
              />
            )}
            {alert.confirm ? (
              <div className="mt-5 flex flex-col gap-2 sm:flex-row">
                <button type="button" className="btn-danger flex-1" onClick={() => close(true)}>
                  {alert.confirmText}
                </button>
                <button type="button" className="btn-secondary flex-1" onClick={() => close(false)}>
                  {alert.cancelText || "Cancel"}
                </button>
              </div>
            ) : (
              <button type="button" className="btn-primary mt-5 min-w-28" onClick={() => close(true)}>
                OK
              </button>
            )}
          </div>
        </div>
      )}
    </SweetAlertContext.Provider>
  );
}

export function useSweetAlert() {
  const value = useContext(SweetAlertContext);
  if (!value) throw new Error("useSweetAlert must be used inside SweetAlertProvider");
  return value;
}
