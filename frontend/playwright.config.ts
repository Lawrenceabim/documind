import { defineConfig } from "@playwright/test";

// Runs against a stack that is already up: `docker compose up`, or `npm run dev`.
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  use: {
    baseURL: process.env.SITE_URL ?? "http://localhost:3000",
    // Without a graphics card a frame of a 3D scene can take a second, and every click waits for
    // frames. The scenes hold still here, except in the test about the landing page.
    contextOptions: { reducedMotion: "reduce" },
    trace: process.env.CI ? "retain-on-failure" : "off",
  },
});
