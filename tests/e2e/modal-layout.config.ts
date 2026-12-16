import { defineConfig } from '@playwright/test';

// Offline browser checks. No backend, .env or provider connections.
export default defineConfig({
  testDir: '.',
  testMatch: 'modal-layout.spec.ts',
  workers: 1,
  timeout: 45000,
  use: { headless: true, reducedMotion: 'reduce', channel: process.env.E2E_BROWSER_CHANNEL || undefined },
  outputDir: '../../.local/test-artifacts/modal-layout/results',
  reporter: [['line']],
});
