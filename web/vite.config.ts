import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The Python API serves the built app at /app/, so assets must be addressed from there.
export default defineConfig({
  plugins: [react()],
  base: "/app/",
  build: { outDir: "../src/market_agents/static/app", emptyOutDir: true },
  server: {
    port: 5173,
    proxy: {
      "/c": "http://127.0.0.1:8000",
      "/admin": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
    },
  },
});
