import { defineConfig } from "@playwright/test";

// Isolated component checks: inline fixtures, no backend server or provider calls.
export default defineConfig({
  testDir: ".",
  testMatch: "brand-panels.spec.ts",
  workers: 1,
  timeout: 45000,
  expect: { timeout: 10000 },
  use: {
    headless: true,
    channel: process.env.E2E_BROWSER_CHANNEL || undefined,
    screenshot: "only-on-failure",
  },
  outputDir: "../../.local/test-artifacts/brand-panels/results",
  reporter: [["line"]],
});
