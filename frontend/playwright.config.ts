import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  use: {
    baseURL: "http://127.0.0.1:3215",
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined },
  },
  webServer: {
    command: "npm run dev -- --hostname 127.0.0.1 --port 3215",
    url: "http://127.0.0.1:3215/author/sign-in",
    env: {
      // All calls to these fixture endpoints are intercepted by the tests.
      NEXT_PUBLIC_API_URL: "https://blog-api.example.test",
      NEXT_PUBLIC_LOCAL_AUTHOR_MODE: "false",
      NEXT_PUBLIC_COGNITO_USER_POOL_ID: "us-east-1_TestPool",
      NEXT_PUBLIC_COGNITO_CLIENT_ID: "testauthorclient",
      NEXT_TELEMETRY_DISABLED: "1",
    },
    timeout: 120_000,
  },
});
