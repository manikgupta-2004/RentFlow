/**
 * Frontend API base URL configuration.
 * Automatically targets local Flask during local development, and uses
 * PRODUCTION_API_BASE when hosted on Vercel or another static host.
 */

(function configureRentFlowApi() {
  const PRODUCTION_API_BASE = "https://your-rentflow-backend.onrender.com/api";
  const host = window.location.hostname;
  const isLocal = host === "127.0.0.1" || host === "localhost" || host === "";

  if (!window.RENTFLOW_API_BASE) {
    window.RENTFLOW_API_BASE = isLocal
      ? "http://127.0.0.1:5001/api"
      : PRODUCTION_API_BASE;
  }
})();
