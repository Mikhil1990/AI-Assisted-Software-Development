import { defineConfig } from "@playwright/test";

// Visual-regression baselines for the design system (unit A6). Deliberately NOT wired
// into `npm test`: vitest is the suite that must stay green on every change, and this
// needs a browser binary (`npx playwright install chromium`) that CI here does not have.
// Run it by hand — `npm run test:visual` — when a change touches tokens.css, styles.css or a
// primitive in src/components/ui/.
//
// `testMatch` is `.pw.ts`, not the usual `.spec.ts`: vitest's default include globs
// `**/*.{test,spec}.*`, so a Playwright spec named `.spec.ts` would be collected by
// vitest as well and fail there.
export default defineConfig({
  testDir: "./src/test/visual",
  testMatch: "**/*.pw.ts",
  // The story page is server-rendered by vite dev; `base: "/app/"` puts it under /app/.
  webServer: {
    command: "npx vite --port 5173 --strictPort",
    url: "http://localhost:5173/app/src/test/visual/story.html",
    reuseExistingServer: true,
    timeout: 60_000,
  },
  use: {
    baseURL: "http://localhost:5173/app/",
    viewport: { width: 1100, height: 900 }, // views set their own
    deviceScaleFactor: 1,
  },
  // A design-system refactor should move zero pixels, so the threshold is zero.
  expect: { toHaveScreenshot: { maxDiffPixels: 0 } },
});
