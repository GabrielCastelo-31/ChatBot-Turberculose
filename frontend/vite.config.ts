import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [tailwindcss()],
  server: {
    proxy: {
      "/api": {
        target: "http://backend:8000",
        headers: { "X-Forwarded-Proto": "http" },
      },
    },
  },
});
