import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

const PORT = 8431;
const cli = process.env.RETAIL_QE ?? "../.venv/bin/retail-qe";

// Runs against the built app, served by the real Python server. Build first: npm run build
export default defineConfig({
  testDir: "e2e",
  workers: 1, // the server runs one hunt at a time
  timeout: 150_000,
  use: { baseURL: `http://127.0.0.1:${PORT}`, channel: process.env.CI ? undefined : "chrome" },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 800 } } },
    { name: "phone", use: { viewport: { width: 390, height: 844 }, hasTouch: true } },
  ],
  webServer: {
    command: `${cli} serve --no-open --port ${PORT} --runs-dir "${mkdtempSync(join(tmpdir(), "qe-e2e-"))}"`,
    url: `http://127.0.0.1:${PORT}/api/options`,
    reuseExistingServer: false,
  },
});
