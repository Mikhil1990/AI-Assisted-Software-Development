/**
 * Minimal hand-rolled Markdown -> HTML converter for the report Webview — headings,
 * bold/italic, inline code, fenced code blocks, and flat bullet lists. Same "good
 * enough, no external dependency" philosophy as agent_core/integrations/html_markdown.py
 * (that one converts the other direction, HTML -> Markdown, for synced docs) rather than
 * pulling in markdown-it or similar for a single report-rendering view.
 */

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderInline(text: string): string {
  let escaped = escapeHtml(text);
  escaped = escaped.replace(/`([^`]+)`/g, "<code>$1</code>");
  escaped = escaped.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  escaped = escaped.replace(/(?<!\*)\*([^*]+)\*(?!\*)/g, "<em>$1</em>");
  return escaped;
}

export function renderMarkdown(markdown: string): string {
  const lines = markdown.split("\n");
  const html: string[] = [];
  let inCodeBlock = false;
  let inList = false;

  const closeListIfOpen = () => {
    if (inList) {
      html.push("</ul>");
      inList = false;
    }
  };

  for (const line of lines) {
    if (line.trim().startsWith("```")) {
      if (inCodeBlock) {
        html.push("</pre>");
        inCodeBlock = false;
      } else {
        closeListIfOpen();
        html.push("<pre>");
        inCodeBlock = true;
      }
      continue;
    }
    if (inCodeBlock) {
      html.push(escapeHtml(line));
      continue;
    }

    const headingMatch = line.match(/^(#{1,6})\s+(.*)$/);
    if (headingMatch) {
      closeListIfOpen();
      const level = headingMatch[1].length;
      html.push(`<h${level}>${renderInline(headingMatch[2])}</h${level}>`);
      continue;
    }

    const bulletMatch = line.match(/^[-*]\s+(.*)$/);
    if (bulletMatch) {
      if (!inList) {
        html.push("<ul>");
        inList = true;
      }
      html.push(`<li>${renderInline(bulletMatch[1])}</li>`);
      continue;
    }

    closeListIfOpen();
    if (line.trim() === "") {
      html.push("");
    } else {
      html.push(`<p>${renderInline(line)}</p>`);
    }
  }
  closeListIfOpen();
  if (inCodeBlock) html.push("</pre>");

  return html.join("\n");
}
