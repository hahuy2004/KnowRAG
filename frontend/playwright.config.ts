import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  retries: 0,
  timeout: 60_000,
  outputDir: "../.local/playwright-results",
  reporter: "list",
  use: {
    baseURL: process.env.STAGE2_BASE_URL,
    channel: process.env.DA_BROWSER_CHANNEL || undefined,
    headless: true,
    screenshot: "off",
    trace: "off",
    video: "off"
  }
});
