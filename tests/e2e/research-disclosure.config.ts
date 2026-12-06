import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: ".", testMatch: "research-disclosure.spec.ts", workers: 1, timeout: 45000,
  use: { headless: true, channel: process.env.E2E_BROWSER_CHANNEL || undefined },
  outputDir: "../../.local/test-artifacts/research-disclosure/results", reporter: [["line"]],
});
