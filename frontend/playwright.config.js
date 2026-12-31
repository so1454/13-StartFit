import { defineConfig } from "@playwright/test";
const production = process.env.TEST_PRODUCTION === "1";
export default defineConfig({
  testDir: "./tests",
  fullyParallel: true,
  workers: 2,
  reporter: "list",
  timeout: 25000,
  use: {
    baseURL: production ? "http://127.0.0.1:4173" : "http://127.0.0.1:5173",
    channel: "chrome",
    headless: true,
    viewport: { width: 1440, height: 1100 },
    trace: "retain-on-failure",
  },
  webServer: {
    command: production
      ? "node node_modules/vite/bin/vite.js preview --host 127.0.0.1"
      : "node node_modules/vite/bin/vite.js --host 127.0.0.1",
    url: production ? "http://127.0.0.1:4173" : "http://127.0.0.1:5173",
    reuseExistingServer: !process.env.CI,
  },
});
