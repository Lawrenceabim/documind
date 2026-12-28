import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    // Same address for the site and the API, as in the Docker setup (ADR 0012). The host
    // must stay as it is, because Django compares it with the page's address.
    proxy: { "/api": { target: "http://localhost:8000", changeOrigin: false } },
  },
  // Fonts stay separate files, because the content security policy blocks data: URLs.
  build: { assetsInlineLimit: 0 },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});
