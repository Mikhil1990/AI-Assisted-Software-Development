// unit U42 (ADR 0234 §2, ADR 0236, spec phase-b/85 VD10): what the code docs say about the claims a
// drafted section makes, shown above the text a person is asked to sign. Advice only — it never
// disables Approve or Reject (ADR 0039). Marks come from the section lookup's `claim_checks` field.
import { useState } from "react";
import { FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { CLAIM_CHECKS } from "../copy";
import type { BrainClaim, ClaimChecks, ClaimLink } from "../api";

const chip = "inline-flex items-center gap-1 rounded-sm border border-border bg-surface-sunken px-1.5 py-px font-mono text-xs text-fg";

function chipLabel(link: ClaimLink): string {
  const base = link.target_kind === "route" ? link.target_path : link.target_path.split("/").pop() || link.target_path;
  return link.target_name ? `${base} · ${link.target_name}` : base;
}

// One chip per distinct label — a line often carries a file link and a name link to the same file.
function LinkChips({ links }: { links: ClaimLink[] }) {
  const seen = new Set<string>();
  return (
    <>
      {links.map((link, i) => {
        const label = chipLabel(link);
        if (seen.has(label)) return null;
        seen.add(label);
        return (
          <span key={i} className={chip} title={`${link.target_path} — ${link.page_key}:${link.line_no}`}>
            <FileText className="size-3" aria-hidden />
            {label}
          </span>
        );
      })}
    </>
  );
}

export type ClaimChoice = "leave" | "keep_as_plan" | "remove";

function Flagged({
  claim,
  choice,
  onChoice,
  decisions,
}: {
  claim: BrainClaim;
  choice?: ClaimChoice;
  onChoice?: (c: ClaimChoice) => void;
  decisions?: boolean;
}) {
  return (
    <li className="flex flex-col gap-1 border-l-2 border-warning-border pl-2" data-testid="claim-flagged">
      <span className="text-sm text-fg">&ldquo;{claim.quote}&rdquo;</span>
      {!decisions && <span className="text-xs font-semibold text-warning">{CLAIM_CHECKS.notFound}</span>}
      {(claim.cited_lines.length > 0 || claim.links.length > 0) && (
        <span className="flex flex-wrap items-center gap-1 text-xs text-muted">
          {CLAIM_CHECKS.whatDocsSay}
          {claim.cited_lines.map((l) => (
            <code key={l} className="font-mono">{l}</code>
          ))}
          <LinkChips links={claim.links} />
        </span>
      )}
      {claim.action === "kept_as_plan" && <span className="text-xs text-muted">{CLAIM_CHECKS.keptAsPlan}</span>}
      {onChoice && !claim.action && (
        <select
          aria-label={`${CLAIM_CHECKS.choiceLabel}: ${claim.quote}`}
          className="w-fit rounded-sm border border-border bg-surface px-1.5 py-1 text-xs text-fg"
          value={choice ?? "leave"}
          onChange={(e) => onChoice(e.target.value as ClaimChoice)}
        >
          <option value="leave">{CLAIM_CHECKS.leave}</option>
          <option value="keep_as_plan">{CLAIM_CHECKS.keepAsPlan}</option>
          <option value="remove">{CLAIM_CHECKS.remove}</option>
        </select>
      )}
    </li>
  );
}

function Other({ claim }: { claim: BrainClaim }) {
  return (
    <li className="flex flex-col gap-1 text-xs text-muted">
      <span className="text-fg">&ldquo;{claim.quote}&rdquo;</span>
      {claim.mark === "found" ? (
        <span className="flex flex-wrap gap-1">
          <LinkChips links={claim.links} />
        </span>
      ) : (
        <span>{CLAIM_CHECKS.notChecked}: {claim.reason}</span>
      )}
    </li>
  );
}

// `onApply` is given only while the card is a pending, version-current sign-off (VD10); it posts every
// choice at once. Approve and Reject are never tied to it (ADR 0039). `decisions` is the §09 card
// (phase-b/86 VD3): a record is what was decided, so its contradictions are listed under their own
// heading with no keep/remove choice and no Apply.
export default function ClaimChecksPanel({
  checks,
  onApply,
  decisions,
}: {
  checks: ClaimChecks | null | undefined;
  decisions?: boolean;
  onApply?: (actions: { claim_id: string; action: "keep_as_plan" | "remove" }[]) => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [choices, setChoices] = useState<Record<string, ClaimChoice>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const actions = Object.entries(choices).flatMap(([claim_id, c]) =>
    c === "leave" ? [] : [{ claim_id, action: c }],
  );
  const apply = async () => {
    if (!onApply || actions.length === 0) return;
    setBusy(true);
    setError("");
    try {
      await onApply(actions);
      setChoices({});
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  let body;
  if (checks == null) {
    body = <p className="m-0 text-sm text-muted">{CLAIM_CHECKS.notCheckedYet}</p>;
  } else if (checks.status === "error") {
    body = <p className="m-0 text-sm text-muted">{CLAIM_CHECKS.couldNotCheck} {checks.error}</p>;
  } else {
    const claims = checks.claims_json;
    const flagged = claims.filter((c) => c.mark === "not_found");
    const found = claims.filter((c) => c.mark === "found");
    const unchecked = claims.filter((c) => c.mark === "not_checked");
    const limits = checks.limits_json ?? {};
    body = (
      <>
        {flagged.length === 0 ? (
          <p className="m-0 text-sm text-muted">{CLAIM_CHECKS.nothingFlagged}</p>
        ) : (
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {decisions && <li className="list-none text-sm font-semibold text-fg">{CLAIM_CHECKS.decisionsHeading}</li>}
            {flagged.map((c) => (
              <Flagged
                key={c.claim_id}
                claim={c}
                decisions={decisions}
                choice={choices[c.claim_id]}
                onChoice={onApply && !decisions ? (v) => setChoices({ ...choices, [c.claim_id]: v }) : undefined}
              />
            ))}
          </ul>
        )}
        {onApply && !decisions && flagged.some((c) => !c.action) && (
          <div className="flex flex-col gap-1">
            <Button type="button" size="sm" variant="secondary" className="w-fit" disabled={actions.length === 0 || busy} onClick={apply}>
              {busy ? CLAIM_CHECKS.applying : CLAIM_CHECKS.apply}
            </Button>
            <span className="text-xs text-faint">{CLAIM_CHECKS.applyHint}</span>
            {error && <span className="text-xs text-danger" role="alert">{CLAIM_CHECKS.applyFailed} {error}</span>}
          </div>
        )}
        {found.length + unchecked.length > 0 && (
          <div className="flex flex-col gap-1">
            <button
              type="button"
              className="w-fit cursor-pointer border-0 bg-transparent p-0 text-xs text-accent hover:underline"
              aria-expanded={open}
              onClick={() => setOpen(!open)}
            >
              {found.length} {CLAIM_CHECKS.found} · {unchecked.length} {CLAIM_CHECKS.notChecked}
            </button>
            {open && (
              <ul className="m-0 flex list-none flex-col gap-2 p-0">
                {[...found, ...unchecked].map((c) => (
                  <Other key={c.claim_id} claim={c} />
                ))}
              </ul>
            )}
          </div>
        )}
        {(limits.dropped || (limits.repos_without_docs ?? []).length > 0) && (
          <p className="m-0 text-xs text-faint">
            {limits.dropped ? `${limits.dropped} ${CLAIM_CHECKS.droppedNote}. ` : ""}
            {(limits.repos_without_docs ?? []).length > 0
              ? `${CLAIM_CHECKS.noDocsNote} ${(limits.repos_without_docs ?? []).join(", ")}.`
              : ""}
          </p>
        )}
      </>
    );
  }
  return (
    <section className="flex flex-col gap-2 rounded-md border border-border p-3" aria-label={CLAIM_CHECKS.heading} data-testid="claim-checks">
      <h4 className="m-0 text-sm font-semibold text-fg">{CLAIM_CHECKS.heading}</h4>
      {body}
    </section>
  );
}
