import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";
const projectRoot = fileURLToPath(new URL("../../", import.meta.url));
export default defineConfig({
  outputDir: "../../.local/test-artifacts/e2e/results",
  testDir: ".",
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
  reporter: [["list"], ["html", { open: "never", outputFolder: ".local/playwright-report" }]],
  webServer: [
    {
      command: process.env.E2E_PYTHON
        ? `"${process.env.E2E_PYTHON}" scripts/e2e_server.py`
        : "python scripts/e2e_server.py",
      url: "http://127.0.0.1:3101/api/health",
      cwd: projectRoot,
      reuseExistingServer: false,
    },
    {
      command: "npm run dev:fe -- --port 5174",
      url: "http://127.0.0.1:5174",
      env: { PORT: "3101", FOLIO_OFFLINE_TEST: "1" },
      cwd: projectRoot,
      reuseExistingServer: false,
    },
  ],
});
