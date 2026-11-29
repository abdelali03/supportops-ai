import { defineConfig } from "@playwright/test";

const dockerURL = process.env.DOCKER_SMOKE_URL;

export default defineConfig({
  testDir: "./tests/e2e",
  testMatch: dockerURL ? "**/docker.spec.ts" : "**/workflow.spec.ts",
  fullyParallel: false,
  workers: 1,
  timeout: 60000,
  retries: 0,
  use: { baseURL: dockerURL ?? "http://127.0.0.1:3001", browserName: "chromium", headless: true, trace: "retain-on-failure" },
  webServer: dockerURL || process.env.E2E_EXTERNAL_FRONTEND === "1" ? undefined : {
    command: "node node_modules/next/dist/bin/next start --port 3001 --hostname 127.0.0.1",
    url: "http://127.0.0.1:3001", reuseExistingServer: false, timeout: 60000,
  },
});
