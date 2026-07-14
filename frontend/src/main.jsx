import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import AuthBootstrap from "./components/AuthBootstrap.jsx";
import ErrorBoundary from "./components/ErrorBoundary.jsx";
import { SweetAlertProvider } from "./components/SweetAlertProvider.jsx";
import AppRoutes from "./routes/AppRoutes.jsx";
import { enableProductionInspectGuard } from "./utils/productionInspectGuard.js";
import { clearChunkRecoveryAfterStableLoad, recoverFromChunkError } from "./utils/chunkRecovery.js";
import "./styles.css";

enableProductionInspectGuard();
window.addEventListener("vite:preloadError", (event) => {
  event.preventDefault();
  recoverFromChunkError();
});
clearChunkRecoveryAfterStableLoad();

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <SweetAlertProvider>
          <AuthBootstrap>
            <AppRoutes />
          </AuthBootstrap>
        </SweetAlertProvider>
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>
);
