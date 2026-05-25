require("dotenv").config({
  path: `.env.${process.env.TEST_ENV || "uat"}`
});

const { defineConfig } = require('@playwright/test');

const isCI = !!process.env.CI;

module.exports = defineConfig({
  testDir: './tests',

  fullyParallel: true,
  retries: 0,
  workers: isCI ? 1 : 4,

  timeout: 1200000,

  reporter: [
    ['list'],
    ['html', { outputFolder: 'playwright-report', open: 'never' }]
  ],

  use: {
    headless: isCI,
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
    permissions: ['geolocation'],
    ignoreHTTPSErrors: true
  },

  projects: [
    {
      name: 'chromium',
      use: {
        browserName: 'chromium',
        viewport: null,
        launchOptions: {
          args: ['--start-maximized', '--incognito'],
        },
      },
    },
  ],
});