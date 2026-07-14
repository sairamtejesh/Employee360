import React from "react";
import { AlertTriangle, RefreshCcw } from "lucide-react";
import { isChunkLoadError, recoverFromChunkError } from "../utils/chunkRecovery.js";

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error) {
    this.lastError = error;
    if (isChunkLoadError(error)) recoverFromChunkError();
  }

  render() {
    if (!this.state.hasError) return this.props.children;

    return (
      <div className="grid min-h-screen place-items-center bg-slate-50 p-4">
        <div className="panel max-w-md p-6 text-center">
          <div className="mx-auto mb-4 grid h-14 w-14 place-items-center rounded-full bg-red-50 text-accent">
            <AlertTriangle size={28} />
          </div>
          <h1 className="text-xl font-black text-ink">Something went wrong</h1>
          <p className="mt-2 text-sm leading-6 text-slate-600">
            The workspace could not finish loading. Please refresh the page and try again.
          </p>
          <button type="button" className="btn-primary mt-5" onClick={() => window.location.reload()}>
            <RefreshCcw size={16} /> Refresh
          </button>
        </div>
      </div>
    );
  }
}
