import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './tests/e2e',
  globalSetup: './tests/global-setup.ts',
  globalTeardown: './tests/global-teardown.ts',
  timeout: 60 * 1000,
  expect: {
    timeout: 10 * 1000,
  },
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL || 'http://127.0.0.1:3005',
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: [
    {
      command: '.venv\\Scripts\\python.exe scripts\\start_e2e_backend.py',
      cwd: '..',
      env: {
        ...process.env,
        DATABASE_URL: 'sqlite+aiosqlite:///D:/ATLAS/data/e2e_test_temp.db',
        PORT: '8085',
        ATLAS_E2E_MODE: '1',
        ATLAS_TESTING: '1',
        CORS_ORIGINS: '["http://localhost:3000","http://127.0.0.1:3000","http://localhost:3005","http://127.0.0.1:3005"]',
      },
      url: 'http://127.0.0.1:8085/api/v1/health',
      timeout: 60 * 1000,
      reuseExistingServer: true,
    },
    {
      command: 'node node_modules/vite/bin/vite.js --port 3005 --host 127.0.0.1',
      env: {
        ...process.env,
        VITE_API_URL: '',
        VITE_PROXY_TARGET: 'http://127.0.0.1:8085',
      },
      url: 'http://127.0.0.1:3005',
      timeout: 60 * 1000,
      reuseExistingServer: true,
    },
  ],
});

