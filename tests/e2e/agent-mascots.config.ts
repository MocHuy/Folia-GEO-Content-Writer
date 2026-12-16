import { defineConfig } from "@playwright/test";

// Frontend interactions need no API, credentials, .env or model provider.
export default defineConfig({
  testDir: ".", testMatch: "agent-mascots.spec.ts", workers: 1,
  timeout: 30000, expect: { timeout: 5000 }, reporter: "list",
  use: { baseURL: "http://127.0.0.1:5175", headless: true, channel: process.env.E2E_BROWSER_CHANNEL || undefined, screenshot: "only-on-failure" },
  webServer: {
    command: "npm run dev:fe -- --port 5175", url: "http://127.0.0.1:5175",
    env: { FOLIO_OFFLINE_TEST: "1" }, reuseExistingServer: false,
  },
});
