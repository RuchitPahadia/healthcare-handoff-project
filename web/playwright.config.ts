import { defineConfig } from '@playwright/test'

// Uses the Edge that is already installed, so nothing is downloaded. Set
// BROWSER_CHANNEL=chrome where there is no Edge. One worker: a laptop with 8 GB of
// memory runs one app and one browser at a time.
export default defineConfig({
  testDir: 'e2e',
  outputDir: 'test-results',
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 10_000 },
  reporter: 'list',
  use: {
    channel: process.env.BROWSER_CHANNEL ?? 'msedge',
    timezoneId: 'Asia/Kolkata',
    viewport: { width: 1366, height: 768 },
    colorScheme: 'light',
  },
})
