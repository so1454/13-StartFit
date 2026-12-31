import { defineConfig } from "@playwright/test";
import base from "./playwright.config.js";

const python =
  process.platform === "win32"
    ? "../.venv/Scripts/python.exe"
    : "../.venv/bin/python";
const baseURL = "http://127.0.0.1:45173";

export default defineConfig({
  ...base,
  testMatch: "**/auth.integration.js",
  workers: 1,
  use: { ...base.use, baseURL, trace: "off" },
  webServer: [
    {
      command: `"${python}" tests/auth_server.py`,
      port: 45800,
      reuseExistingServer: false,
    },
    {
      command:
        "node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 45173 --strictPort",
      url: baseURL,
      env: {
        VITE_API_BASE_URL: "/api/v1",
        STARTFIT_API_PROXY: "http://127.0.0.1:45800",
      },
      reuseExistingServer: false,
    },
  ],
});
