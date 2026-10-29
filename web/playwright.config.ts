import { defineConfig, devices } from "@playwright/test";

const port = process.env["PERNOCTA_E2E_PORT"] ?? "18765";

// End to end against `pernocta serve` on the spec example, in the two browsers the app is
// tested in (ADR 0024 §2). The app must be built first: `npm run e2e` does both.
export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: false,
  workers: 1, // one server, one project: tests that write see each other's changes
  use: { baseURL: `http://localhost:${port}`, screenshot: "only-on-failure" },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "firefox", use: { ...devices["Desktop Firefox"] } },
  ],
  webServer: {
    command: "node scripts/e2e-server.mjs",
    url: `http://localhost:${port}/`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
