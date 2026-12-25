import { defineConfig } from '@playwright/test'

// Runs against a help desk that is already started with sample data.
export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  use: { baseURL: process.env.HELPDESK_URL ?? 'http://127.0.0.1:8090', channel: process.env.BROWSER_CHANNEL, screenshot: 'only-on-failure' },
})
