// The one place a raw provider string reaches the screen.
//
// Every AccessDenied dump, authorization-id URL and STS ARN the three clouds return goes
// through here, and the contract of this module is that it renders that string BYTE FOR
// BYTE: no truncation, no re-wrapping, no interpretation, selectable and copy-pasteable
// (ADR 0081 §5; ADR 0083 §4.3 / VD11 — "the provider's exact text, honestly marked").
// The disclosure changes only whether it is on screen *right now*; it is always one click
// away and never conditional on a match, a class, or a status.
//
// `headline` — when the caller found a hedged reading in `knownErrors.ts` — renders ABOVE
// the raw block. It is additive by construction: this component has no branch in which a
// headline replaces, shortens or suppresses the text below it.

import { useState } from "react";
import { matchKnownError } from "./knownErrors";

/**
 * The one-line outcome for a compact status row, and whether anything was left over.
 *
 * `rest` being non-empty is the ONLY thing that makes the disclosure necessary — when a
 * detail is already a single short line, that line *is* the verbatim text and there is
 * nothing hidden to reveal.
 */
export function summariseDetail(detail: string | null | undefined): {
  line: string;
  truncated: boolean;
} {
  const text = (detail ?? "").trim();
  if (!text) return { line: "", truncated: false };
  // First line, then first sentence — whichever ends sooner. A provider dump's first
  // line is almost always the human-readable half, with the ids and URLs after it.
  const firstLine = text.split(/\r?\n/, 1)[0]!.trim();
  const sentenceEnd = firstLine.search(/[.!?](\s|$)/);
  let line = sentenceEnd > 0 ? firstLine.slice(0, sentenceEnd + 1) : firstLine;
  if (line.length > 140) line = `${line.slice(0, 139).trimEnd()}…`;
  return { line, truncated: line.length < text.length };
}

/**
 * The raw provider response, behind a closed disclosure.
 *
 * Renders nothing at all when there is no text — an absent provider response is not the
 * same as an empty one, and inventing an empty block for it would be its own small lie.
 */
export function RawProviderResponse({
  raw,
  label = "Show provider response",
  headline,
  defaultOpen = false,
}: {
  raw: string | null | undefined;
  label?: string;
  /** A hedged reading from `knownErrors.ts`, or nothing. Never replaces `raw`. */
  headline?: string | null;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const text = raw ?? "";
  if (!text.trim()) return null;
  return (
    <div className="cloud-raw">
      {headline && <p className="cloud-raw-headline">{headline}</p>}
      <details open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
        <summary>{open ? "Hide provider response" : label}</summary>
        {/* `user-select: text` and a monospace face are the whole point: this is the
            string a customer pastes into a support ticket or a cloud console search. */}
        <pre className="cloud-raw-block">
          <code>{text}</code>
        </pre>
      </details>
    </div>
  );
}

/**
 * The full failure presentation for a raw string: hedged headline if we recognise it,
 * the caller's own wording if we do not, and the verbatim text under both.
 *
 * `unrecognisedCopy` is what the surface says on a miss. It is a required argument rather
 * than a default because the two callers say it differently — one is a per-attempt guide,
 * the other a stored grant error — and a shared default would flatten that into copy that
 * fits neither.
 */
export function ProviderFailure({
  raw,
  unrecognisedCopy,
  label,
}: {
  raw: string | null | undefined;
  unrecognisedCopy: string;
  label?: string;
}) {
  if (!raw || !raw.trim()) return null;
  const match = matchKnownError(raw);
  return (
    <div className="cloud-provider-failure">
      {!match && <p className="cloud-raw-headline">{unrecognisedCopy}</p>}
      <RawProviderResponse raw={raw} headline={match?.headline ?? null} label={label} />
    </div>
  );
}
