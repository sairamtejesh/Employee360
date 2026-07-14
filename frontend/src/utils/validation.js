export function trimValue(value) {
  return String(value ?? "").trim();
}

export function normalizeCCode(value) {
  return trimValue(value).toUpperCase().replace(/[^A-Z0-9_-]/g, "");
}

export function normalizeOtp(value) {
  return trimValue(value).replace(/\D/g, "").slice(0, 6);
}

export function compactText(value, maxLength = 500) {
  return trimValue(value).replace(/\s+/g, " ").slice(0, maxLength);
}

export function fieldError(condition, message) {
  return condition ? message : "";
}

export function apiMessage(err, fallback = "Something went wrong. Please try again.") {
  if (!err) return fallback;
  if (typeof err === "string") return err;
  if (err.message) return err.message;
  const firstKey = Object.keys(err || {})[0];
  const firstValue = firstKey ? err[firstKey] : null;
  if (Array.isArray(firstValue)) return firstValue[0];
  if (typeof firstValue === "string") return firstValue;
  return fallback;
}
