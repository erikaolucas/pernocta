import { defineConfig, devices } from "@playwright/test";

export const EXAMPLE = Number(process.env["PERNOCTA_E2E_PORT"] ?? 18765);
export const SYNTHETIC = EXAMPLE + 2;

// End to end against `pernocta serve`, in the two browsers the app is tested in (ADR 0024
// §2): on the spec example, and on a 300-element project for the panning budget. The app
// must be built first: `npm run e2e` does both.
export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: false,
  workers: 1, // one server per project: tests that write see each other's changes
  use: { baseURL: `http://localhost:${EXAMPLE}`, screenshot: "only-on-failure" },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "firefox", use: { ...devices["Desktop Firefox"] } },
  ],
  webServer: [
    {
      command: "node scripts/e2e-server.mjs",
      url: `http://localhost:${EXAMPLE}/`,
      env: { PERNOCTA_E2E_PORT: String(EXAMPLE) },
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: "node scripts/e2e-server.mjs",
      url: `http://localhost:${SYNTHETIC}/`,
      env: { PERNOCTA_E2E_PORT: String(SYNTHETIC), PERNOCTA_E2E_PROJECT: "synthetic" },
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
});
