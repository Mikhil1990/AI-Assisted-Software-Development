import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, Check, Pencil, Search } from "lucide-react";
import { fetchCriticalClarificationProposals, postProfileAnswer } from "../../api";
import { optionLabel } from "../../copy";
import type {
  CriticalClarificationProposal,
  OntologyField,
  ProductQuestion,
  RepoConnection,
  RepoReadiness,
} from "../../types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { INPUT, SubHeading } from "../../components/card-parts";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { parseJsonList } from "./PartsTree";
import { repoLabel } from "./repos";
import { LINE, WARN } from "./ui";

// ADR 0140 §2: the AI writes the questions, a person answers them. Newest moment first
// — a question about a repository just added is more urgent than one about the product
// as a whole, which in turn beats one about a single repository's first read.
export const MOMENT_RANK: Record<string, number> = { new_repo: 0, cross_repo: 1, repo: 2 };

type AnswerBody = { option?: string; text?: string; unknown?: boolean; dismiss?: boolean };

const ITEM = "flex flex-col gap-3 rounded-md border border-border bg-surface p-4";
// One choice as a selectable row: the radio stays (keyboard and screen readers get a real
// radio group), the row lights up when it is picked.
const OPTION =
  "flex cursor-pointer items-center gap-2 rounded-sm border border-border px-3 py-2 text-sm text-fg hover:bg-surface-sunken has-[:checked]:border-accent has-[:checked]:bg-accent-soft";
const OPTIONS = "grid gap-1.5 sm:grid-cols-2";

function QuestionCard({
  question,
  repos,
  optionLabels,
  onAnswer,
}: {
  question: ProductQuestion;
  repos: RepoConnection[];
  // The question's field's own option names from the ontology, when it has one.
  optionLabels: Record<string, string> | null | undefined;
  onAnswer: (id: string, body: AnswerBody) => Promise<void>;
}) {
  const [choice, setChoice] = useState("");
  const [other, setOther] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const options = parseJsonList(question.options_json);
  const sources = parseJsonList(question.source_repo_ids_json)
    .map((id) => repos.find((r) => r.id === id))
    .filter((r): r is RepoConnection => !!r)
    .map((r) => repoLabel(r.remote_url));
  // What the model saw that made it ask. A note's `arc42_section:NN` marker is not evidence.
  const evidence = question.evidence && !question.evidence.startsWith("arc42_section:") ? question.evidence : null;

  async function send(body: AnswerBody) {
    setBusy(true);
    setError(null);
    try {
      await onAnswer(question.id, body);
    } catch (e) {
      // Review Note 5: a member answering a question that changes workspace settings
      // gets the server's 403 and the question stays open — shown here, not swallowed.
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const answerable = choice === "__other__" ? other.trim().length > 0 : choice.length > 0;

  return (
    <li className={ITEM}>
      <fieldset className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0">
        <legend className="mb-1 p-0 text-sm font-medium text-fg">{question.question}</legend>
        {(evidence || sources.length > 0) && (
          <p className="m-0 line-clamp-2 text-xs text-muted" title={evidence ?? undefined}>
            <Search className="mr-1 inline size-3 align-[-1px]" aria-hidden />
            {evidence ? `Based on ${evidence}` : "Found"}
            {sources.length > 0 ? ` · in ${sources.join(", ")}` : ""}
          </p>
        )}
        <div className={OPTIONS}>
          {options.map((option) => (
            <label key={option} className={OPTION}>
              <input
                type="radio"
                name={`question-${question.id}`}
                checked={choice === option}
                disabled={busy}
                onChange={() => setChoice(option)}
              />
              {optionLabel(option, optionLabels, question.fact_key ?? undefined)}
            </label>
          ))}
          <label className={OPTION}>
            <input
              type="radio"
              name={`question-${question.id}`}
              checked={choice === "__other__"}
              disabled={busy}
              onChange={() => setChoice("__other__")}
            />
            Something else
          </label>
        </div>
        {choice === "__other__" && (
          <input
            className={`${INPUT} w-full`}
            aria-label="Your own answer"
            value={other}
            disabled={busy}
            onChange={(e) => setOther(e.target.value)}
          />
        )}
      </fieldset>
      {error ? <ErrorState error={error} /> : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          disabled={busy || !answerable}
          onClick={() => send(choice === "__other__" ? { text: other.trim() } : { option: choice })}
        >
          Save answer
        </Button>
        <Button variant="ghost" size="sm" disabled={busy} onClick={() => send({ unknown: true })}>
          I don&apos;t know
        </Button>
        <Button variant="ghost" size="sm" disabled={busy} onClick={() => send({ dismiss: true })}>
          Dismiss
        </Button>
      </div>
    </li>
  );
}

// ADR 0157 §3: one `auto` proposal on a required field — something the understanding run
// found on its own — offered as a finding to confirm. A sibling of `QuestionCard`, not a
// reuse: a proposal has no question row. The answer route is the same
// `POST /api/profile/answers`. No Dismiss — on a question it only posts `unknown=True`
// (ADR 0155 §3), so here it would duplicate *I don't know* exactly.
function ProposalCard({
  field,
  fieldKey,
  value,
  onAnswer,
}: {
  // `null` when `GET /api/ontology` failed — the card still renders (it is the blocker),
  // named by its raw key with a free-text input, rather than hiding what stops the step.
  field: OntologyField | null;
  fieldKey: string;
  value: unknown;
  onAnswer: (fieldKey: string, body: { value?: unknown; unknown?: boolean }) => Promise<void>;
}) {
  const [changing, setChanging] = useState(false);
  const [choice, setChoice] = useState("");
  const [other, setOther] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const options = field?.enum_values ?? [];
  const label = field?.label ?? fieldKey;
  const shown = typeof value === "string" ? value : JSON.stringify(value);

  async function send(body: { value?: unknown; unknown?: boolean }) {
    setBusy(true);
    setError(null);
    try {
      await onAnswer(fieldKey, body);
    } catch (e) {
      // `cloud_provider` writes through to `org_runtime_config`, so a member's Confirm
      // comes back 403 — shown on the card that made the call, and the proposal stays.
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const replacement = options.length > 0 ? (choice === "__other__" ? other.trim() : choice) : text.trim();

  return (
    <li className={ITEM}>
      <div className="flex flex-col gap-1">
        <span className="text-xs font-medium text-muted">{label}</span>
        <p className="m-0 text-sm text-fg">
          We found: <strong>{options.length > 0 ? optionLabel(shown, field?.option_labels, fieldKey) : shown}</strong>. Is
          that right?
        </p>
      </div>
      {changing && (
        <fieldset className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0">
          <legend className="mb-1 p-0 text-xs font-medium text-muted">What should it be?</legend>
          {options.length > 0 ? (
            <>
              <div className={OPTIONS}>
                {options.map((option) => (
                  <label key={option} className={OPTION}>
                    <input
                      type="radio"
                      name={`proposal-${fieldKey}`}
                      checked={choice === option}
                      disabled={busy}
                      onChange={() => setChoice(option)}
                    />
                    {optionLabel(option, field?.option_labels, fieldKey)}
                  </label>
                ))}
                <label className={OPTION}>
                  <input
                    type="radio"
                    name={`proposal-${fieldKey}`}
                    checked={choice === "__other__"}
                    disabled={busy}
                    onChange={() => setChoice("__other__")}
                  />
                  Something else
                </label>
              </div>
              {choice === "__other__" && (
                <input
                  className={`${INPUT} w-full`}
                  aria-label="Your own answer"
                  value={other}
                  disabled={busy}
                  onChange={(e) => setOther(e.target.value)}
                />
              )}
            </>
          ) : (
            <input
              className={`${INPUT} w-full`}
              aria-label={label}
              value={text}
              disabled={busy}
              onChange={(e) => setText(e.target.value)}
            />
          )}
        </fieldset>
      )}
      {error ? <ErrorState error={error} /> : null}
      <div className="flex flex-wrap items-center gap-2">
        {changing ? (
          <>
            <Button size="sm" disabled={busy || replacement.length === 0} onClick={() => send({ value: replacement })}>
              {/* A free-text answer may be matched to an option by a model (ADR 0264 §3). */}
              {busy ? "Saving…" : "Save answer"}
            </Button>
            <Button variant="ghost" size="sm" disabled={busy} onClick={() => setChanging(false)}>
              Cancel
            </Button>
          </>
        ) : (
          <>
            <Button size="sm" disabled={busy} onClick={() => send({ value })}>
              <Check className="size-3.5" aria-hidden />
              Yes, that&apos;s right
            </Button>
            <Button variant="secondary" size="sm" disabled={busy} onClick={() => setChanging(true)}>
              <Pencil className="size-3.5" aria-hidden />
              Change
            </Button>
          </>
        )}
        <Button variant="ghost" size="sm" disabled={busy} onClick={() => send({ unknown: true })}>
          I don&apos;t know
        </Button>
      </div>
    </li>
  );
}

// ADR 0155 §6: one free-text note, turned into proposed answers for the still-unresolved
// critical fields (never a write), then applied — only the ones the person keeps ticked —
// through the same `postProfileAnswer` every other answer uses. Behind its trigger.
function ClarifyCritical({
  orgId,
  productId,
  profileId,
  onApplied,
}: {
  orgId: string;
  productId: string;
  profileId: string;
  onApplied: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [proposals, setProposals] = useState<CriticalClarificationProposal[] | null>(null);
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  // ADR 0264 §3: the suggest call waits on a model, so the button says what it is doing.
  const [suggesting, setSuggesting] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function handleSuggest() {
    if (!text.trim()) return;
    setBusy(true);
    setSuggesting(true);
    setError(null);
    setUnavailable(false);
    try {
      const res = await fetchCriticalClarificationProposals(orgId, productId, text.trim());
      setProposals(res.proposals);
      setUnavailable(res.unavailable);
      setChecked(new Set(res.proposals.map((p) => p.field_key)));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
      setSuggesting(false);
    }
  }

  async function handleConfirm() {
    if (!proposals) return;
    setBusy(true);
    setError(null);
    try {
      for (const p of proposals.filter((p) => checked.has(p.field_key))) {
        await postProfileAnswer({ product_profile_id: profileId, field_key: p.field_key, value: p.value });
      }
      setText("");
      setProposals(null);
      setChecked(new Set());
      setOpen(false);
      await onApplied();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <Button variant="secondary" size="sm" className="self-start" onClick={() => setOpen(true)}>
        Clarify these
      </Button>
    );
  }
  const hasProposals = !!proposals && proposals.length > 0;
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken p-3">
      <label htmlFor="clarify-critical" className="text-xs font-medium text-muted">
        Tell us anything that answers these, in your own words
      </label>
      <textarea
        id="clarify-critical"
        className={`${INPUT} min-h-16 w-full resize-y`}
        placeholder="For example: we use Azure, and alerts go to #ops in Slack"
        value={text}
        disabled={busy}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant={hasProposals ? "secondary" : "default"}
          size="sm"
          disabled={busy || !text.trim()}
          onClick={handleSuggest}
        >
          {suggesting ? "Checking your note…" : "Suggest answers"}
        </Button>
        <Button variant="ghost" size="sm" disabled={busy} onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
      {error ? <ErrorState error={error} /> : null}
      {unavailable && <p className={LINE}>We couldn&apos;t work that out right now. Try again in a moment.</p>}
      {proposals && proposals.length === 0 && !unavailable && (
        <p className={LINE}>That didn&apos;t answer any of them. Try being more specific.</p>
      )}
      {hasProposals && (
        <>
          <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
            {proposals.map((p) => (
              <li key={p.field_key}>
                <label className={OPTION}>
                  <input
                    type="checkbox"
                    checked={checked.has(p.field_key)}
                    disabled={busy}
                    onChange={(e) =>
                      setChecked((prev) => {
                        const next = new Set(prev);
                        if (e.target.checked) next.add(p.field_key);
                        else next.delete(p.field_key);
                        return next;
                      })
                    }
                  />
                  <span>
                    <strong>{p.label}</strong>: {p.value}
                  </span>
                </label>
              </li>
            ))}
          </ul>
          <Button size="sm" className="self-start" disabled={busy || checked.size === 0} onClick={handleConfirm}>
            Use these answers
          </Button>
        </>
      )}
    </div>
  );
}

// Step 3's body. D13 (2026-09-17): five situations that used to share one sentence are
// told apart here, from reads the page already has — `repos.all_read`/`read`/`declared`
// and `last_understood_at` ride on `GET .../runtime-config`. "The pass never ran" and "the
// pass failed" share wording: nothing stored tells them apart.
export function ProductQuestions({
  questions,
  hasAnsweredAny,
  repos,
  readiness,
  readinessError,
  lastUnderstoodAt,
  error,
  orgId,
  productId,
  profileId,
  unresolvedCritical,
  resolvedCritical,
  criticalFieldName,
  isCriticalField,
  fieldFor,
  proposals,
  onAnswerField,
  onClarified,
  rerun,
  onAnswer,
}: {
  questions: ProductQuestion[] | null;
  // Whether any question has ever reached answered/dismissed — the signal that tells
  // "never interviewed" apart from "just finished answering, derivation not run yet"
  // when `lastUnderstoodAt` is still null in both cases.
  hasAnsweredAny: boolean;
  repos: RepoConnection[];
  readiness: RepoReadiness | null;
  readinessError: unknown;
  lastUnderstoodAt: string | null;
  error: unknown;
  orgId: string;
  productId: string | null;
  profileId: string | null;
  // ADR 0155: the critical fields left unanswered (the page-level warning's list), and the
  // questions that left them so — the per-question marker's data.
  unresolvedCritical: string[];
  resolvedCritical: ProductQuestion[];
  criticalFieldName: (fieldKey: string) => string;
  // ADR 0155 §1: whether a question's field feeds a live integration. `false` for every
  // field when the ontology could not be read — then no split is claimed.
  isCriticalField: (fieldKey: string | null) => boolean;
  fieldFor: (fieldKey: string) => OntologyField | undefined;
  // ADR 0157 §3/§4: the `auto` proposals that keep step 3 open (`autoProposalKeys`), joined
  // to the ontology for their label and enum options. Same set the step header counts.
  proposals: { fieldKey: string; field: OntologyField | null; value: unknown }[];
  onAnswerField: (fieldKey: string, body: { value?: unknown; unknown?: boolean }) => Promise<void>;
  onClarified: () => Promise<void>;
  rerun: (emphasis: "primary" | "secondary") => JSX.Element;
  onAnswer: (id: string, body: AnswerBody) => Promise<string | null>;
}) {
  const ordered = useMemo(
    () =>
      [...(questions ?? [])].sort((a, b) => {
        const rank = (MOMENT_RANK[a.moment] ?? 9) - (MOMENT_RANK[b.moment] ?? 9);
        return rank !== 0 ? rank : a.created_at.localeCompare(b.created_at);
      }),
    [questions],
  );
  const needed = ordered.filter((q) => isCriticalField(q.fact_key));
  const goodToHave = ordered.filter((q) => !isCriticalField(q.fact_key));
  // ADR 0148: an answer that landed on "other" comes back with a warning. The answered
  // question leaves the open queue on the reload, unmounting its card — so the warning is
  // held here, above the list, until the next answer.
  const [lastWarning, setLastWarning] = useState<{ question: string; text: string } | null>(null);

  async function answer(id: string, body: AnswerBody) {
    setLastWarning(null);
    const question = ordered.find((q) => q.id === id)?.question ?? "";
    const warning = await onAnswer(id, body);
    if (warning) setLastWarning({ question, text: warning });
  }

  function list(items: ProductQuestion[]) {
    return (
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {items.map((q) => (
          <QuestionCard
            key={q.id}
            question={q}
            repos={repos}
            optionLabels={q.fact_key ? fieldFor(q.fact_key)?.option_labels : null}
            onAnswer={answer}
          />
        ))}
      </ul>
    );
  }

  // The open queue alone.
  function questionsBody() {
    if (ordered.length === 0) {
      if (!lastUnderstoodAt) {
        return (
          <p className={LINE}>
            {hasAnsweredAny
              ? "Every question is answered. Re-run understanding to use your answers."
              : "Every repository is read. We haven't worked out any questions yet."}
          </p>
        );
      }
      // A run happened and legitimately had nothing to ask. With findings above, this is
      // no longer the whole body.
      if (proposals.length > 0) return null;
      return <p className={LINE}>No open questions.</p>;
    }
    if (needed.length === 0 || goodToHave.length === 0) {
      return (
        <section className="flex flex-col gap-2">
          <SubHeading>Questions for you · {ordered.length}</SubHeading>
          {list(ordered)}
        </section>
      );
    }
    return (
      <>
        <section className="flex flex-col gap-2">
          <SubHeading>
            Needed so your connected tools work · {needed.length}
          </SubHeading>
          {list(needed)}
        </section>
        <section className="flex flex-col gap-2">
          <SubHeading>Good to have · {goodToHave.length}</SubHeading>
          {list(goodToHave)}
        </section>
      </>
    );
  }

  // 1 — we could not read the queue. Never "No open questions."
  if (error) return <ErrorState error={error} />;
  // 1b — the readiness this step gates on could not be read. Never "0 of 0 read".
  if (readinessError) return <p className={LINE}>We couldn&apos;t check which repositories are read. Reload to try again.</p>;
  if (!readiness) return <Loading />;
  // 2 — gated: say how many are read, and where to fix it.
  if (!readiness.all_read) {
    const total = readiness.declared ?? readiness.connected;
    return (
      <div className="flex flex-col gap-2">
        <p className={LINE}>
          {readiness.read} of {total} {total === 1 ? "repository" : "repositories"} read. Questions start once every
          repository is read.
        </p>
        <Link to={`/orgs/${orgId}/product?tab=repos`} className="inline-flex items-center gap-1 self-start text-sm">
          Connect or re-read repositories <ArrowRight className="size-3.5" aria-hidden />
        </Link>
      </div>
    );
  }
  if (questions === null) return <Loading />;

  // ADR 0157 §3: the findings render above the open queue in every state below, including
  // "no open questions". `rerun` renders exactly once — the main action only when nothing
  // else is left to answer.
  const nothingLeft = ordered.length === 0 && proposals.length === 0;
  return (
    <div className="flex flex-col gap-5">
      {lastWarning && (
        <p className={WARN} role="status">
          <AlertTriangle className="size-4 shrink-0 text-warning" aria-hidden />
          &ldquo;{lastWarning.question}&rdquo;: {lastWarning.text}
        </p>
      )}
      {proposals.length > 0 && (
        <section className="flex flex-col gap-2">
          <SubHeading>Check what we found · {proposals.length}</SubHeading>
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {proposals.map((p) => (
              <ProposalCard key={p.fieldKey} field={p.field} fieldKey={p.fieldKey} value={p.value} onAnswer={onAnswerField} />
            ))}
          </ul>
        </section>
      )}
      {questionsBody()}
      {resolvedCritical.length > 0 && (
        <section className="flex flex-col gap-2">
          <SubHeading>
            <AlertTriangle className="size-3.5 text-warning" aria-hidden />
            Needs attention
          </SubHeading>
          <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
            {resolvedCritical.map((q) => {
              const name = criticalFieldName(q.fact_key ?? "");
              return (
                <li key={q.id} className="flex flex-wrap items-center gap-2 text-sm text-muted">
                  {q.question}
                  <Tooltip content={`This affects ${name}. It may not work as expected.`}>
                    <span tabIndex={0} className="rounded-pill">
                      <Badge tone="warning">
                        <AlertTriangle aria-hidden />
                        Needs attention
                      </Badge>
                    </span>
                  </Tooltip>
                </li>
              );
            })}
          </ul>
        </section>
      )}
      {unresolvedCritical.length > 0 && productId && profileId && (
        <ClarifyCritical orgId={orgId} productId={productId} profileId={profileId} onApplied={onClarified} />
      )}
      <div className="border-t border-border pt-4">{rerun(nothingLeft ? "primary" : "secondary")}</div>
    </div>
  );
}
