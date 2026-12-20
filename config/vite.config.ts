import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  envDir: process.env.FOLIO_OFFLINE_TEST === "1" ? false : undefined,
  server: {
    host: process.env.VITE_HOST || "127.0.0.1",
    port: 5173,
    strictPort: true,
    watch: {
      ignored: ["**/.local/**", "**/.venv/**", "**/test-results/**"],
    },
    proxy: {
      "/api": {
        target: `http://${process.env.BACKEND_HOST || "127.0.0.1"}:${process.env.PORT || 3001}`,
        // Keep the browser Host for the backend's localhost check.
        changeOrigin: false,
      },
      "/preview": `http://${process.env.BACKEND_HOST || "127.0.0.1"}:${process.env.PORT || 3001}`,
    },
  },
});
