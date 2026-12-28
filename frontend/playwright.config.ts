import { defineConfig } from "@playwright/test";

// Runs against a stack that is already up: `docker compose up`, or `npm run dev`.
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  use: {
    baseURL: process.env.SITE_URL ?? "http://localhost:3000",
    trace: process.env.CI ? "retain-on-failure" : "off",
  },
});
