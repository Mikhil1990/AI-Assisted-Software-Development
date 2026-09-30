import { useCallback, useEffect, useRef } from "react";
import { NavLink, useNavigate, useParams } from "react-router-dom";
import Markdown from "../components/Markdown";
import { HELP_DOCS } from "../helpContent.generated";
import { headingSlug } from "../components/Markdown";
import { PROSE } from "../components/card-parts";
import { cn } from "@/lib/utils";

// The customer help pages. The markdown under docs/help/ is the only authored copy;
// scripts/render_help_docs.py renders it into helpContent.generated.ts and refuses to
// render at all if a page picks up an internal reference (see that script's docstring).
// Nothing here retypes prose, and nothing here fetches — the content ships in the bundle.
//
// Deliberately NOT nested under /orgs/:orgId (App.tsx): help must open for someone whose
// org has nothing connected yet and for someone holding no role at all, because that is
// exactly who reaches for it. There is no org-scoped data on this screen to gate.

const HELP_BASE = "/app/help/";

export default function Help() {
  const { slug } = useParams<{ slug: string }>();
  const navigate = useNavigate();
  const bodyRef = useRef<HTMLDivElement>(null);

  // An unknown slug falls back to the first page rather than 404ing. A stale link from a
  // colleague should land somewhere useful, not on an error.
  const doc = HELP_DOCS.find((d) => d.slug === slug) ?? HELP_DOCS[0];

  // Jump to the top when moving between pages — without this the next page opens
  // scrolled to wherever the previous one was, which on a long reference page reads as a
  // broken link.
  useEffect(() => {
    // `?.` on the method too: scrollIntoView is absent under jsdom and in a few older
    // browsers, and scrolling is a nicety — it must never take the page down with it.
    bodyRef.current?.scrollIntoView?.({ block: "start" });
  }, [doc.slug]);

  /**
   * Keep help-to-help and in-page links inside the app.
   *
   * Markdown.tsx renders every anchor with `target="_blank"` on purpose — it is the same
   * renderer that shows untrusted uploaded packets, and that setting is not relaxed here.
   * Instead this intercepts clicks on the two link kinds that are ours: `/app/help/…`
   * (rewritten by the generator) routes client-side, and `#heading` scrolls. Everything
   * else — every external URL — is left entirely alone and still opens in a new tab.
   */
  const onClick = useCallback(
    (e: React.MouseEvent<HTMLDivElement>) => {
      // Let modified clicks ("open in new tab", middle-click) do their normal thing.
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
      const anchor = (e.target as HTMLElement).closest("a");
      const href = anchor?.getAttribute("href");
      if (!href) return;

      if (href.startsWith("#")) {
        e.preventDefault();
        document.getElementById(href.slice(1))?.scrollIntoView?.({ behavior: "smooth", block: "start" });
        return;
      }
      if (href.startsWith(HELP_BASE)) {
        e.preventDefault();
        // basename is "/app", so strip it before handing the path to the router.
        navigate(href.slice("/app".length));
      }
    },
    [navigate]
  );

  return (
    <div className="flex flex-col gap-5 md:grid md:grid-cols-[200px_minmax(0,1fr)] md:items-start md:gap-8">
      <nav
        aria-label="Help pages"
        className="flex gap-1 overflow-x-auto md:sticky md:top-6 md:flex-col md:overflow-visible"
      >
        {HELP_DOCS.map((d) => (
          <NavLink
            key={d.slug}
            to={`/help/${d.slug}`}
            className={({ isActive }) =>
              cn(
                "block whitespace-nowrap rounded-sm px-3 py-2 text-sm no-underline hover:no-underline md:whitespace-normal",
                isActive || d.slug === doc.slug
                  ? "bg-accent-soft font-semibold text-accent-fg"
                  : "text-muted hover:bg-surface-sunken hover:text-fg",
              )
            }
          >
            {d.nav}
          </NavLink>
        ))}
      </nav>

      {/* Wide tables scroll inside the column and long identifiers wrap, so a guide never puts
          the page into a sideways scroll; fenced blocks scroll rather than wrap, because
          wrapping a command someone is about to copy changes what they copy. */}
      <article
        ref={bodyRef}
        onClick={onClick}
        className={cn(
          PROSE,
          "min-w-0 max-w-[76ch] [&_.prose-agent_table]:max-w-full [&_.prose-agent_:not(pre)>code]:[overflow-wrap:anywhere]",
        )}
      >
        <OnThisPage markdown={doc.markdown} />
        <Markdown headingIds>{doc.markdown}</Markdown>
      </article>
    </div>
  );
}

/**
 * A contents list built from the page's own level-2 headings. Derived from the markdown
 * rather than authored, so it cannot drift from the page, and the ids match what
 * `Markdown headingIds` puts in the DOM because both use `headingSlug`.
 */
function OnThisPage({ markdown }: { markdown: string }) {
  const headings = markdown
    .split("\n")
    // Only outside fenced code — a "## " inside a shell block is a comment, not a heading.
    .reduce<{ inFence: boolean; out: string[] }>(
      (acc, line) => {
        if (line.trimStart().startsWith("```")) return { inFence: !acc.inFence, out: acc.out };
        if (!acc.inFence && line.startsWith("## ")) acc.out.push(line.slice(3).trim());
        return acc;
      },
      { inFence: false, out: [] }
    ).out;

  if (headings.length < 3) return null;

  return (
    <details className="mb-6 rounded-md border border-border bg-surface-sunken px-4 py-3 text-sm">
      <summary className="cursor-pointer font-semibold text-fg">On this page</summary>
      <ul className="m-0 mt-2 grid list-none gap-1.5 p-0">
        {headings.map((h) => (
          <li key={h}>
            <a href={`#${headingSlug(h)}`} className="text-muted hover:text-accent-fg">
              {h.replace(/[*`]/g, "")}
            </a>
          </li>
        ))}
      </ul>
    </details>
  );
}
