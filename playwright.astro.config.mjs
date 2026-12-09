import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests/browser',
  testMatch: 'astro.spec.mjs',
  workers: 1,
  timeout: 60_000,
  outputDir: '.artifacts/browser/results',
  reporter: [['list'], ['json', { outputFile: '.artifacts/browser/report.json' }]],
  use: {
    browserName: 'chromium',
    timezoneId: 'UTC',
    locale: 'en-US',
    launchOptions: process.env.CAPITOL_BROWSER_EXECUTABLE
      ? { executablePath: process.env.CAPITOL_BROWSER_EXECUTABLE } : {},
  },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1440, height: 900 } } },
    { name: 'mobile', use: { viewport: { width: 390, height: 844 } } },
  ],
});
