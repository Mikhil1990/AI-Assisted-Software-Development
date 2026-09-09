import { expect, test } from "@playwright/test";

// One full-page screenshot per theme of the story page, which mounts the real Approvals
// list (nine gate types) plus a standalone DecisionActions. Between them they render
// every primitive in src/components/ui.tsx — Button in all three variants, Card, Field,
// Disclosure, Chip in all three age bands.
for (const theme of ["light", "dark"] as const) {
  test(`approvals inbox — ${theme}`, async ({ page }) => {
    await page.goto(`src/test/visual/story.html?theme=${theme}`);
    await page.waitForSelector(".approval-card");
    // Expand every disclosure so the collapsed bodies are compared too, not just summaries.
    await page.evaluate(() => document.querySelectorAll("details").forEach((d) => (d.open = true)));
    await page.waitForTimeout(300);
    await expect(page).toHaveScreenshot(`approvals-${theme}.png`, { fullPage: true });
  });
}
