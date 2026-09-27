import { useEffect, useRef, useState } from "react";
import { ChevronDown, type LucideIcon } from "lucide-react";
import { Button } from "@/components/ui/button";

// Pieces shared by the Inbox card (Approvals.tsx) and the Feature page (Dossier.tsx), so
// both screens clip, reveal and head their content the same way (ADR 0162).

// Agent-written markdown inside a card: headings step down so the card title stays the
// loudest thing on it, and the first heading sits flush with the top of the box.
export const PROSE =
  "text-sm leading-relaxed text-fg [&_h1]:text-md [&_h2]:text-md [&_h3]:text-sm [&_h1,&_h2,&_h3]:mb-1.5 [&_h1,&_h2,&_h3]:mt-4 [&>*:first-child]:mt-0 [&_p]:my-2 [&_ul]:my-2 [&_ol]:my-2";

// A text field, select or textarea on a card (moved from Dossier.tsx; the Product page uses it too).
export const INPUT =
  "rounded-sm border border-border-strong bg-surface px-2.5 py-1.5 font-sans text-sm text-fg outline-none focus:border-accent focus:ring-2 focus:ring-accent-soft";

// Long content is clipped rather than hidden: the reader sees what they are signing at
// once (ADR 0113), and "Show all" opens the rest in place. Clipping is presentation only —
// the full text is in the DOM either way.
export function Clamped({ children }: { children: React.ReactNode }) {
  const [expanded, setExpanded] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const [overflows, setOverflows] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (el) setOverflows(el.scrollHeight > el.clientHeight + 4);
  }, [children]);
  return (
    <div className="flex flex-col gap-1.5">
      {/* The fade is a mask on the clipped box, not a coloured overlay, so it is right on any
          card background. */}
      <div
        ref={ref}
        className={
          expanded
            ? PROSE
            : `${PROSE} max-h-72 overflow-hidden ${overflows ? "[mask-image:linear-gradient(to_bottom,black_75%,transparent)]" : ""}`
        }
      >
        {children}
      </div>
      {(overflows || expanded) && (
        <Button variant="link" size="sm" className="self-start" aria-expanded={expanded} onClick={() => setExpanded((v) => !v)}>
          {expanded ? "Show less" : "Show all"}
          <ChevronDown className={`size-3.5 transition-transform ${expanded ? "rotate-180" : ""}`} aria-hidden />
        </Button>
      )}
    </div>
  );
}

// The chevron-button visual shared by every disclosure control on a card (Reveal below,
// and SectionCard's whole-block collapse — phase-b/80, ADR 0219 §1): a ghost button whose
// caller owns the open/closed state. whitespace-normal + max-w-full: a label is a sentence
// and must wrap on a phone; the Button primitive's nowrap is for short action-button labels.
export function DisclosureToggle({
  open,
  onToggle,
  label,
  className = "max-w-full self-start whitespace-normal text-left",
}: {
  open: boolean;
  onToggle: () => void;
  label: React.ReactNode;
  className?: string;
}) {
  return (
    <Button variant="ghost" size="sm" className={className} aria-expanded={open} onClick={onToggle}>
      <ChevronDown className={`size-3.5 shrink-0 transition-transform ${open ? "" : "-rotate-90"}`} aria-hidden />
      {label}
    </Button>
  );
}

// A quiet reveal for background material that is *not* what is being signed. It always
// starts closed — never opened by who is looking (ADR 0018/0037).
export function Reveal({ label, children }: { label: React.ReactNode; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex flex-col gap-2">
      <DisclosureToggle open={open} onToggle={() => setOpen((v) => !v)} label={label} />
      {open && <div className="rounded-md border border-border bg-surface-sunken p-3 text-sm">{children}</div>}
    </div>
  );
}

// A small label over one part of a card body ("Why", "Commands to run").
export function SubHeading({ children }: { children: React.ReactNode }) {
  return (
    <h4 className="m-0 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted">
      {children}
    </h4>
  );
}

// Raw JSON, for the one "Raw data" reveal a card is allowed.
export function RawJson({ value }: { value: unknown }) {
  return (
    <pre className="m-0 max-h-80 overflow-auto whitespace-pre-wrap break-all font-mono text-xs text-muted">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

// A page's summary strip (ADR 0162 principle 6): counts first, lists after. Used by the
// Inbox and Activity. A tile's icon takes its colour only while the count is non-zero.
export interface SummaryTile {
  label: string;
  value: number | string;
  icon: LucideIcon;
  tone: string;
}

export function SummaryTiles({ tiles, className = "" }: { tiles: SummaryTile[]; className?: string }) {
  return (
    <dl className={`m-0 grid max-w-[960px] grid-cols-2 gap-2 sm:grid-cols-4 ${className}`}>
      {tiles.map(({ label, value, icon: Icon, tone }) => (
        <div key={label} className="flex items-center gap-3 rounded-md border border-border bg-surface px-3.5 py-2.5 shadow-1">
          <Icon className={`size-4 shrink-0 ${value !== 0 && value !== "—" ? tone : "text-faint"}`} aria-hidden />
          <div className="flex min-w-0 flex-col">
            <dd className="m-0 text-lg font-semibold leading-tight text-fg tabular-nums">{value}</dd>
            <dt className="text-xs leading-tight text-muted">{label}</dt>
          </div>
        </div>
      ))}
    </dl>
  );
}
