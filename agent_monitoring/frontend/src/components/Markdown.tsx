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

export default function Markdown({ children }: { children: string }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml components={components}>
        {children}
      </ReactMarkdown>
    </div>
  );
}
