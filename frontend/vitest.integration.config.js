import { defineConfig } from "vitest/config";
// Runs the real src/services/api.js against a RUNNING backend (default http://127.0.0.1:8000). Usage: npm run test:integration
export default defineConfig({
  test: { environment: "node", globals: true, include: ["src/test/integration/**/*.test.js"], testTimeout: 60000, hookTimeout: 60000 },
});
