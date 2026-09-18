import { expect, test } from "@playwright/test";

// Visual baselines for the redesigned SPA (ADR 0162), taken from the story harness
// (story.tsx), which mounts the real pages and shell on fixture data. Two kinds:
//  - the Inbox with every disclosure expanded, per theme (the original design-system check);
//  - one shot per main view, per theme, plus the shell + Inbox at 390px (phone top bar).
// Time is frozen so "6m ago" style text cannot move a pixel. The viewport is tall and the
// shots are NOT `fullPage`: full-page mode paints sticky bars over the content.
const FROZEN = new Date("2026-09-19T12:00:00Z");
const VIEWS: [name: string, query: string][] = [
  ["shell-inbox", "view=shell"],
  ["home", "view=home"],
  ["activity", "view=activity"],
  ["run", "view=run"],
  ["product-overview", "view=product&tab=overview"],
  ["product-setup", "view=product&tab=setup"],
  ["product-repositories", "view=product&tab=repos"],
  ["settings", "view=settings"],
  ["agents", "view=agents"],
];

async function settle(page: import("@playwright/test").Page) {
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(600);
}

for (const theme of ["light", "dark"] as const) {
  test(`approvals inbox — ${theme}`, async ({ page }) => {
    await page.clock.install({ time: FROZEN });
    await page.goto(`src/test/visual/story.html?theme=${theme}`);
    await page.waitForSelector(".approval-card");
    // Expand every disclosure so the collapsed bodies are compared too, not just summaries.
    await page.evaluate(() => document.querySelectorAll("details").forEach((d) => (d.open = true)));
    await settle(page);
    await expect(page).toHaveScreenshot(`approvals-${theme}.png`, { fullPage: true });
  });

  for (const [name, query] of VIEWS) {
    test(`${name} — ${theme}`, async ({ page }) => {
      await page.setViewportSize({ width: 1440, height: 2000 });
      await page.clock.install({ time: FROZEN });
      await page.goto(`src/test/visual/story.html?${query}&theme=${theme}`);
      await settle(page);
      await expect(page).toHaveScreenshot(`${name}-${theme}.png`);
    });
  }
}

test("shell + inbox at 390px — light", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 1800 });
  await page.clock.install({ time: FROZEN });
  await page.goto("src/test/visual/story.html?view=shell&theme=light");
  await settle(page);
  await expect(page).toHaveScreenshot("shell-inbox-390-light.png");
});
