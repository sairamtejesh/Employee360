import { useEffect, useState } from "react";
import api from "../api/client.js";
import BrandMark from "./BrandMark.jsx";
import { getAccessToken, getUser, hydrateSession, saveUser } from "../utils/auth.js";

export default function AuthBootstrap({ children }) {
  const [ready, setReady] = useState(false);

  useEffect(() => {
    async function restoreSession() {
      try {
        await hydrateSession();
        if (getAccessToken()) {
          const response = await api.get("/auth/profile/");
          await saveUser(response.data);
        }
      } catch {
        // Keep the durable local session intact during temporary network or API failures.
      } finally {
        setReady(true);
      }
    }

    restoreSession();
  }, []);

  if (!ready) return <SplashScreen />;
  return children;
}

function SplashScreen() {
  return (
    <div className="splash-screen">
      <div className="splash-card" role="status" aria-live="polite">
        <BrandMark size="xl" />
        <div>
          <h1>MyHub</h1>
          <p>Engage. Empower. Excel.</p>
        </div>
        <div className="splash-loader" aria-hidden="true" />
      </div>
    </div>
  );
}
