import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: process.env.VITE_HOST || "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": `http://${process.env.BACKEND_HOST || "127.0.0.1"}:${process.env.PORT || 3001}`,
      "/preview": `http://${process.env.BACKEND_HOST || "127.0.0.1"}:${process.env.PORT || 3001}`,
    },
  },
});
