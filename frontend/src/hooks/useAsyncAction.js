import { useCallback, useRef, useState } from "react";

export default function useAsyncAction(action) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const inFlight = useRef(false);

  const run = useCallback(async (...args) => {
    if (inFlight.current) return null;
    inFlight.current = true;
    setLoading(true);
    setError("");
    try {
      return await action(...args);
    } catch (err) {
      const message = err?.message || "Something went wrong. Please try again.";
      setError(message);
      throw err;
    } finally {
      inFlight.current = false;
      setLoading(false);
    }
  }, [action]);

  return { run, loading, error, setError };
}
