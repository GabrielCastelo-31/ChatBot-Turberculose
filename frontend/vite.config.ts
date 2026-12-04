import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
  server: {
    proxy: {
      "/api": {
        // Proxy apenas do servidor de desenvolvimento, dentro da rede Docker interna; TLS termina no proxy de borda.
        target: "http://backend:8000", // NOSONAR
        headers: { "X-Forwarded-Proto": "http" },
      },
    },
  },
});
