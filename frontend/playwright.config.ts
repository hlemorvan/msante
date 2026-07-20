import { defineConfig, devices } from '@playwright/test'

/**
 * These E2E tests exercise the real stack (gateway + agents +
 * patient-record-service + frontend), not a mocked backend -- consistent
 * with the rest of this prototype, where every claim is backed by an
 * actual run. `webServer` brings up `docker compose up --build` from the
 * repo root if it isn't already running; `reuseExistingServer: true` means
 * a stack you already started manually (faster iteration) is reused
 * instead of being rebuilt every run.
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  expect: { timeout: 30_000 }, // real LLM calls can take several seconds
  fullyParallel: false,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: 'http://localhost:3000',
    trace: 'on-first-retry',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: 'docker compose up --build',
    cwd: '..',
    url: 'http://localhost:8010/healthz',
    timeout: 300_000,
    reuseExistingServer: true,
  },
})
