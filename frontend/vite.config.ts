import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// dev 模式下把 /api 代理到后端（默认 8765）；生产由后端直接托管 dist
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.MATRAIX_API_TARGET || "http://127.0.0.1:8765",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    chunkSizeWarningLimit: 900,
  },
});
