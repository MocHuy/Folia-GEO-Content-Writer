import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: ".", testMatch: "newsroom-welcome.spec.ts", workers: 1, timeout: 30000,
  use: { headless: true, channel: process.env.E2E_BROWSER_CHANNEL || undefined },
  outputDir: "../../.local/test-artifacts/newsroom-welcome/results", reporter: "list",
});
