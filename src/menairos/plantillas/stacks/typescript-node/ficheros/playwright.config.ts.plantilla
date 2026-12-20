import { defineConfig } from "@playwright/test";

const url = "http://127.0.0.1:4173";

export default defineConfig({
  testDir: "web/e2e",
  outputDir: ".cache/playwright",
  forbidOnly: true,
  reporter: "list",
  use: {
    baseURL: url,
    // El navegador solo llega al servidor de los tests: lo demás va a un proxy que no existe. Así una
    // captura no enseña datos de fuera. No amplíes `bypass`.
    proxy: { server: "http://127.0.0.1:9", bypass: new URL(url).host },
  },
  webServer: {
    command: "npm run build && npm run preview",
    url,
    reuseExistingServer: false,
  },
});
