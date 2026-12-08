import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Production: `dist` раздаётся тем же FastAPI-процессом, поэтому base "/".
// Dev: /api проксируется на локальный backend (CORS уже открыт для :5173).
export default defineConfig({
  base: "/",
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8010",
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 4173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8010",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
});
