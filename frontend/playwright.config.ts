import { defineConfig, devices } from '@playwright/test';
import os from 'node:os';
import path from 'node:path';

/** End-to-end tests: the real backend (fresh SQLite file, USDA staples only, no INDB) and the real frontend,
 * driven in Chromium the way a person uses the app. Run with `npx playwright test`. */
const API_PORT = 8011;
const WEB_PORT = 5174;
const db = path.join(os.tmpdir(), `smarty-e2e-${Date.now()}.db`).replace(/\\/g, '/');

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  expect: { timeout: 15_000 },
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: 'retain-on-failure',
    ...devices['Desktop Chrome'],
  },
  webServer: [
    {
      command: `python -m uvicorn app.main:app --app-dir ../backend --port ${API_PORT}`,
      url: `http://localhost:${API_PORT}/health`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: {
        DATABASE_URL: `sqlite:///${db}`,
        FOODS_PATH: path.join(os.tmpdir(), 'smarty-e2e-no-indb.json'),
        JWT_SECRET: 'e2e-secret-that-is-long-enough-for-hs256',
        ENVIRONMENT: 'test',
        RATE_LIMIT_ENABLED: 'false',
        CORS_ORIGINS: `http://localhost:${WEB_PORT}`,
        GROQ_API_KEY: '',
        GROQ: '',
        SMTP_HOST: '',
      },
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: { VITE_API_URL: `http://localhost:${API_PORT}` },
    },
  ],
});
