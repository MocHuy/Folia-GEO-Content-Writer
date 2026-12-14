import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

export default defineConfig({
  ...base, testDir: ".", testMatch: "content-calendar.spec.ts",
  use: { ...base.use, baseURL: "http://127.0.0.1:5186", timezoneId: "Asia/Ho_Chi_Minh" },
  outputDir: "../../.local/test-artifacts/content-calendar", reporter: "list",
  webServer: [
    { command: '".venv/bin/python" scripts/e2e_server.py', cwd: "../..", url: "http://127.0.0.1:3101/api/health",
      timeout: 45000, env: { E2E_CALENDAR_DAY: "2026-12-13" }, reuseExistingServer: false },
    { command: "npm run build && npm exec vite -- preview --config config/vite.config.ts --host 127.0.0.1 --port 5186 --strictPort", cwd: "../..", url: "http://127.0.0.1:5186",
      env: { PORT: "3101", FOLIO_OFFLINE_TEST: "1" }, reuseExistingServer: false },
  ],
});
