import { isValidElement, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Components } from "react-markdown";

// unit S7 (ADR 0113 §3): the one markdown renderer. `skipHtml` and no `rehype-raw` mean
// raw HTML in the source is never executed — a `customer_upload` packet is untrusted
// input, and an agent's output is not a trusted template. Images render as links rather
// than `<img>` so agent or customer text never makes the viewer's browser fetch a
// third-party resource (VD2).
const components: Components = {
  a: ({ node: _node, href, children, ...rest }) => (
    <a {...rest} href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  ),
  img: ({ src, alt }) => (
    <a href={typeof src === "string" ? src : undefined} target="_blank" rel="noopener noreferrer">
      {alt || src || "image"}
    </a>
  ),
};

// The flattened text of a heading's children, for deriving its anchor id. Headings can
// contain `code`/`strong`/`em` nodes, so this walks rather than assuming a bare string.
function nodeText(node: ReactNode): string {
  if (node === null || node === undefined || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(nodeText).join("");
  if (isValidElement(node)) return nodeText((node.props as { children?: ReactNode }).children);
  return "";
}

/**
 * The anchor id for a heading, using GitHub's slug rule — lowercase, drop everything that
 * is not a word character, space or hyphen, then replace each space (not each *run* of
 * spaces) with a hyphen. Getting that last part wrong is what turns "Security & SecOps"
 * into one hyphen where the authored link expects two, so the in-page link silently dies.
 */
export function headingSlug(text: string): string {
  return text
    .trim()
    .toLowerCase()
    .replace(/[^\w\s-]/g, "")
    .replace(/\s/g, "-");
}

const HEADING_LEVELS = [1, 2, 3, 4, 5, 6] as const;

// Heading components that carry an id, so an authored `[…](#some-heading)` link has
// something to land on. Opt-in (`headingIds`) rather than default: only the long help
// pages have in-page links, and adding ids everywhere would put them in the DOM of every
// approval card for no reader benefit.
const headingComponents: Components = Object.fromEntries(
  HEADING_LEVELS.map((level) => {
    const Tag = `h${level}` as const;
    return [
      Tag,
      ({ node: _node, children, ...rest }: { node?: unknown; children?: ReactNode }) => (
        <Tag {...rest} id={headingSlug(nodeText(children))}>
          {children}
        </Tag>
      ),
    ];
  })
);

export default function Markdown({
  children,
  headingIds = false,
}: {
  children: string;
  /** Give headings anchor ids so in-page `#…` links resolve. Off by default. */
  headingIds?: boolean;
}) {
  return (
    <div className="prose-agent">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        components={headingIds ? { ...components, ...headingComponents } : components}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
