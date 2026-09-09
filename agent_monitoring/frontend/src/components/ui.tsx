import { useId } from "react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { ChevronsDown } from "lucide-react";

/** Brand mark: Lucide `ChevronsDown` — overlapping V strokes, closest public
 *  match to a geometric light-trail V (https://lucide.dev/icons/chevrons-down). */
export function BrandMark({ size = 15 }: { size?: number }) {
  return (
    <span className="brand-mark" aria-hidden>
      <ChevronsDown size={size} strokeWidth={2.4} />
    </span>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        <h1>{title}</h1>
        {description && <p className="page-description">{description}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  );
}

export function SkeletonRows({ rows = 4 }: { rows?: number }) {
  return (
    <div className="skeleton-rows" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="skeleton" style={{ height: 38, opacity: 1 - i * 0.18 }} />
      ))}
    </div>
  );
}


/* ---------------------------------------------------------------------------
   Shared primitives (unit A6, session 1).

   These wrap the class hooks that already live in index.css — `.btn`/`.btn-*`,
   `.card`, `.field`, `.tech-detail`, `.chip`. They introduce no new visual design:
   the point is that a screen stops hand-assembling `<button className="btn btn-danger">`
   and stops reaching for an inline style when a spacing token would do.
   --------------------------------------------------------------------------- */

type ButtonVariant = "default" | "primary" | "success" | "danger" | "ghost";

/** The `.btn` family. `variant` picks the `.btn-*` modifier; "default" is the bare
 *  `.btn`, which is a real variant here (most buttons in the app are unmodified). */
export function Button({
  variant = "default",
  size = "md",
  className,
  ...rest
}: {
  variant?: ButtonVariant;
  size?: "sm" | "md";
} & ButtonHTMLAttributes<HTMLButtonElement>) {
  const classes = ["btn"];
  if (variant !== "default") classes.push(`btn-${variant}`);
  if (size === "sm") classes.push("btn-sm");
  if (className) classes.push(className);
  // `type` defaults to "submit" inside a form, which is never what these want.
  return <button type="button" {...rest} className={classes.join(" ")} />;
}

/** The `.card` surface. `id` is passed through because several cards are deep-link
 *  anchors (`#run-<id>`), and dropping it would break those links. */
export function Card({
  className,
  id,
  children,
}: {
  className?: string;
  id?: string;
  children: ReactNode;
}) {
  return (
    <div id={id} className={className ? `card ${className}` : "card"}>
      {children}
    </div>
  );
}

/** A labelled control: a real `<label htmlFor>` bound to the control's id, plus optional
 *  hint and error text. The id is generated here and handed to the caller, so the
 *  label/control association cannot be forgotten or wired to the wrong element. */
export function Field({
  label,
  hint,
  error,
  className,
  children,
}: {
  label: ReactNode;
  hint?: ReactNode;
  error?: ReactNode;
  className?: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <div className={className ? `field ${className}` : "field"}>
      <label htmlFor={id}>{label}</label>
      {children(id)}
      {hint && <p className="hint">{hint}</p>}
      {error && <p className="field-error">{error}</p>}
    </div>
  );
}

/** A `<details>` disclosure.
 *
 *  `open` is typed as a plain boolean and every caller passes a LITERAL. It must never be
 *  derived from who is viewing — role, persona slot, org membership or permission. ADR
 *  0018 and ADR 0037 want one shell that renders the same content, in the same default
 *  state, for every member of an org; a disclosure that starts open for an admin and
 *  closed for everyone else is exactly the per-role shell those decisions rule out.
 *  Whether a viewer may *act* is enforced on the server, not by hiding a summary. */
export function Disclosure({
  summary,
  open = false,
  className = "tech-detail",
  children,
}: {
  summary: ReactNode;
  open?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <details className={className} open={open}>
      <summary>{summary}</summary>
      {children}
    </details>
  );
}

/** A pill. `className` carries the tone modifier (`age-band-stalled`, …) — the tones are
 *  domain vocabulary and stay with the caller that knows what they mean. */
export function Chip({
  className,
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return <span className={className ? `chip ${className}` : "chip"}>{children}</span>;
}
