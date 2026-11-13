import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests/e2e",
  workers: 1,
  fullyParallel: false,
  timeout: 45000,
  expect: { timeout: 10000 },
  use: {
    baseURL: "http://127.0.0.1:5174",
    headless: true,
    channel: process.env.E2E_BROWSER_CHANNEL || undefined,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  reporter: [["list"], ["html", { open: "never" }]],
  webServer: [
    {
      command: process.env.E2E_PYTHON
        ? `"${process.env.E2E_PYTHON}" scripts/e2e_server.py`
        : "python scripts/e2e_server.py",
      url: "http://127.0.0.1:3101/api/health",
      reuseExistingServer: false,
    },
    {
      command: "npm run dev:fe -- --port 5174",
      url: "http://127.0.0.1:5174",
      env: { PORT: "3101", FOLIO_OFFLINE_TEST: "1" },
      reuseExistingServer: false,
    },
  ],
});
