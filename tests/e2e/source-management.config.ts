import { defineConfig } from '@playwright/test';
import base from './playwright.config';

// Exercise the production bundle against the isolated offline fixture backend.
export default defineConfig({
  ...base,
  testDir: '.',
  testMatch: 'source-management.spec.ts',
  outputDir: '../../.local/test-artifacts/source-management-ui',
  webServer: [
    ...(Array.isArray(base.webServer) ? base.webServer.slice(0, 1).map(server => ({ ...server, cwd: process.cwd() })) : []),
    { command: 'npx vite preview --config config/vite.config.ts --host 127.0.0.1 --port 5174', url: 'http://127.0.0.1:5174',
      env: { PORT: '3101', FOLIO_OFFLINE_TEST: '1' }, cwd: process.cwd(), reuseExistingServer: false },
  ],
});
