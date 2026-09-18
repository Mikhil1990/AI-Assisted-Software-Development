import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Base "/app/" matches where agent_monitoring/api.py mounts the built bundle
// (StaticFiles at /app) — asset URLs in the built index.html need this prefix baked in
// since the SPA doesn't live at the site root (see api.py's comment on why: the
// existing Jinja2 UI stays at "/" for a rollback path during the v1.5 transition).
export default defineConfig({
  base: "/app/",
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    port: 5173,
    proxy: {
      // Dev-mode convenience: `npm run dev` can call relative /api/* paths and this
      // proxies them to the FastAPI backend, avoiding CORS entirely in dev. The
      // api.py CORSMiddleware covers the case of calling the API's own origin
      // directly (e.g. testing against a non-proxied port) as a fallback.
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
