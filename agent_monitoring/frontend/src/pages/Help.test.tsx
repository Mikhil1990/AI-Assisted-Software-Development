import { describe, expect, it } from "vitest";
import { Route, Routes } from "react-router-dom";
import HelpPage from "./Help";
import { renderWithProviders } from "../test/testUtils";
import { HELP_DOCS } from "../helpContent.generated";

// Help reads :slug via useParams(), so it must render under a matched <Route> — a bare
// MemoryRouter leaves the param undefined and every page falls back to the first one.
function renderHelp(route: string) {
  return renderWithProviders(
    <Routes>
      <Route path="/help/:slug" element={<HelpPage />} />
    </Routes>,
    { route }
  );
}

// Driven by HELP_DOCS rather than a hard-coded list of slugs: the point of this file is to
// cover whatever render_help_docs.py has published, including a page added later.
describe.each(HELP_DOCS.map((d) => [d.slug, d.title] as const))("help page /%s", (slug, title) => {
  it("renders its own H1 and more than two section anchors", () => {
    const { container } = renderHelp(`/help/${slug}`);
    expect(container.querySelector("h1")?.textContent).toContain(title.replace(/[*`]/g, ""));
    expect(container.querySelectorAll("h2[id]").length).toBeGreaterThan(2);
  });

  // The assertion that matters most: a heading-slug regression (in headingSlug, in the
  // `headingIds` prop, or in the contents list) silently turns every "On this page" entry
  // into a dead link, and nothing else in the suite would notice.
  it("has a matching element id for every in-page anchor", () => {
    const { container } = renderHelp(`/help/${slug}`);
    const hashes = Array.from(container.querySelectorAll<HTMLAnchorElement>('a[href^="#"]')).map(
      (a) => a.getAttribute("href")!.slice(1)
    );
    expect(hashes.length).toBeGreaterThan(0);
    const missing = hashes.filter((id) => !container.querySelector(`[id="${CSS.escape(id)}"]`));
    expect(missing).toEqual([]);
  });

  it("has had its help-to-help links rewritten by the generator", () => {
    const { container } = renderHelp(`/help/${slug}`);
    expect(container.querySelectorAll('a[href$=".md"]')).toHaveLength(0);
    expect(container.querySelectorAll('a[href^="/app/help/"]').length).toBeGreaterThan(0);
  });

  // Belt and braces to render_help_docs.py's guard: that one checks the markdown source,
  // this one checks what a customer's eyes actually land on.
  it("leaks no internal reference into the DOM", () => {
    const { container } = renderHelp(`/help/${slug}`);
    const text = container.textContent ?? "";
    for (const banned of [/ADR\s*\d/, /agent_core\//, /phase-[0-9a-z]+\/\d/, /\bratif/i]) {
      expect(text).not.toMatch(banned);
    }
    // "packet" may appear only where a customer types it (a command flag), never in prose —
    // the same line render_help_docs.py's guard draws.
    const prose = container.cloneNode(true) as HTMLElement;
    prose.querySelectorAll("code, pre").forEach((el) => el.remove());
    expect(prose.textContent ?? "").not.toMatch(/\bpacket/i);
  });
});

it("falls back to a rendered page for an unknown slug", () => {
  const { container } = renderHelp("/help/no-such-page");
  expect(container.querySelector("h1")?.textContent).toContain(
    HELP_DOCS[0].title.replace(/[*`]/g, "")
  );
});
