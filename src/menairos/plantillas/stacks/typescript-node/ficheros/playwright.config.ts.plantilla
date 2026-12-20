import { defineConfig } from "@playwright/test";

const url = "http://127.0.0.1:4173";

export default defineConfig({
  testDir: "web/e2e",
  outputDir: ".cache/playwright",
  forbidOnly: true,
  reporter: "list",
  use: { baseURL: url },
  webServer: {
    command: "npm run build && npm run preview",
    url,
    reuseExistingServer: false,
  },
});
