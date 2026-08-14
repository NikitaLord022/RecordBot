import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// База "./" — чтобы собранные ассеты грузились относительными путями независимо от
// того, на каком пути HTTPS-туннель отдаёт приложение.
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: {
    port: 5173,
    // Прокси на встроенный API бота в dev-режиме (см. API_PORT в .env).
    proxy: {
      "/api": {
        target: "http://localhost:8080",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    target: "es2021",
  },
});
