"""Minimal HTML -> Markdown converter for doc-source connectors (Confluence storage
format is server-side XHTML). Not a full-fidelity renderer — handles headings,
paragraphs, bold/italic/code/links, and (non-nested) lists well enough for ingesting
prose documentation into local markdown for Product Understanding to surface as
context. Tables and nested lists degrade to plain text rather than failing.
"""

import re
from html.parser import HTMLParser

_INLINE_END_MARKERS = {
    "strong": "**",
    "b": "**",
    "em": "*",
    "i": "*",
    "code": "`",
}


class _HTMLToMarkdown(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._parts = []
        self._list_stack = []
        self._link_href = None
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        if tag in ("script", "style"):
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = int(tag[1])
            self._parts.append("\n" + "#" * level + " ")
        elif tag == "p":
            self._parts.append("\n\n")
        elif tag == "br":
            self._parts.append("  \n")
        elif tag in _INLINE_END_MARKERS:
            self._parts.append(_INLINE_END_MARKERS[tag])
        elif tag == "pre":
            self._parts.append("\n```\n")
        elif tag in ("ul", "ol"):
            self._list_stack.append(tag)
        elif tag == "li":
            list_type = self._list_stack[-1] if self._list_stack else "ul"
            marker = "-" if list_type == "ul" else "1."
            self._parts.append(f"\n{marker} ")
        elif tag == "a":
            self._link_href = attrs_dict.get("href")
            self._parts.append("[")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        if tag in _INLINE_END_MARKERS:
            self._parts.append(_INLINE_END_MARKERS[tag])
        elif tag == "pre":
            self._parts.append("\n```\n")
        elif tag in ("ul", "ol"):
            if self._list_stack:
                self._list_stack.pop()
        elif tag == "a":
            href = self._link_href or ""
            self._parts.append(f"]({href})")
            self._link_href = None

    def handle_data(self, data):
        if self._skip_depth:
            return
        self._parts.append(data)

    def get_markdown(self) -> str:
        text = "".join(self._parts)
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip() + "\n"


def html_to_markdown(html: str) -> str:
    parser = _HTMLToMarkdown()
    parser.feed(html)
    return parser.get_markdown()
