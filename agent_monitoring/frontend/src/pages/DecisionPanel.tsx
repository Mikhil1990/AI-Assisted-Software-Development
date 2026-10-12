import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from "react";
import { Check, Star, X } from "lucide-react";
import { resolveDecision } from "../api";
import { useToast } from "../components/Toast";
import { Button } from "@/components/ui/button";
import { AGENT_OPTIONS, AI_DECISION, DECISION, SPEC_DECISION_WHY, humaniseKey } from "../copy";
import type { RequestFlowItem } from "./requestFlow";

// unit U54 (ADR 0262, ADR 0263 §1-§3, spec phase-b/97): the large centred panel a question or
// sign-off opens in. It opens only on the person's click (the dock tab or a "Waiting on you"
// link) — `DossierPage` owns the open state and the drafts, never this component, so two
// requests in two browser tabs never share anything. A question is shown one at a time; each
// option may carry a workflow diagram (`flow`) written as untrusted text and rendered as text
// nodes only — never HTML, never markdown.

export type PanelOption = {
  text: string;
  recommended: boolean;
  flow?: string;
  users?: string;
  trade_off?: string;
};
// spec phase-b/98 VD5: a spec decision (`origin: decisions_required`) carries why it blocks.
export type PanelQuestion = { question: string; options: PanelOption[]; whyBlocks?: string };

const str = (v: unknown): string | undefined => (typeof v === "string" && v ? v : undefined);

// The question thread lives in `patch_data.questions` (unit U16). Unknown option keys are ignored;
// `flow`, `users` and `trade_off` are optional. Empty array = the gate is not a question thread.
export function parseQuestionThread(patchData: string | null | undefined): PanelQuestion[] {
  if (!patchData) return [];
  try {
    const data = JSON.parse(patchData);
    if (!Array.isArray(data?.questions)) return [];
    return data.questions.map((q: { question?: unknown; options?: unknown; origin?: unknown; why_blocks?: unknown }) => ({
      question: typeof q?.question === "string" ? q.question : "",
      whyBlocks: q?.origin === "decisions_required" ? str(q?.why_blocks) : undefined,
      options: (Array.isArray(q?.options) ? q.options : [])
        .filter((o: { text?: unknown }) => typeof o?.text === "string")
        .map((o: Record<string, unknown>) => ({
          text: o.text as string,
          recommended: o.recommended === true,
          flow: str(o.flow),
          users: str(o.users),
          trade_off: str(o.trade_off),
        })),
    }));
  } catch {
    return [];
  }
}

export type SignoffParts = { doc: ReactNode; rail: ReactNode; summary: ReactNode; actions: ReactNode };

// Below 768 px the panel is full screen (VD2): the rail shrinks to one summary line and
// Sign / Send back move to the footer (VD10).
function usePhone(): boolean {
  const query = "(max-width: 767px)";
  const [phone, setPhone] = useState(() => typeof window !== "undefined" && !!window.matchMedia?.(query).matches);
  useEffect(() => {
    const m = window.matchMedia?.(query);
    if (!m) return;
    const on = () => setPhone(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  return phone;
}

// VD10: "In this document" — the document column's own headings, the one at the top marked
// current, a click scrolls the document column to it. Read from the rendered DOM so the one
// `SectionCardBody` render path stays the only source of what a signer sees (ADR 0113 §1).
export function DocOutline({ scrollRef }: { scrollRef: RefObject<HTMLElement | null> }) {
  const [heads, setHeads] = useState<{ el: HTMLElement; text: string }[]>([]);
  const [current, setCurrent] = useState(0);
  useEffect(() => {
    const root = scrollRef.current;
    if (!root) return;
    const read = () => {
      const next = Array.from(root.querySelectorAll<HTMLElement>("h2, h3"))
        .map((el) => ({ el, text: (el.textContent ?? "").trim() }))
        .filter((h) => h.text);
      // Same headings → keep the old array, so a burst of DOM updates does not re-bind the scroll listener.
      setHeads((cur) => (cur.length === next.length && cur.every((h, i) => h.el === next[i].el && h.text === next[i].text) ? cur : next));
    };
    read();
    const mo = new MutationObserver(read);
    mo.observe(root, { childList: true, subtree: true });
    return () => mo.disconnect();
  }, [scrollRef]);
  useEffect(() => {
    const root = scrollRef.current;
    if (!root) return;
    const onScroll = () => {
      const top = root.getBoundingClientRect().top + 8;
      let idx = 0;
      heads.forEach((h, i) => {
        if (h.el.getBoundingClientRect().top <= top) idx = i;
      });
      setCurrent(idx);
    };
    onScroll();
    root.addEventListener("scroll", onScroll);
    return () => root.removeEventListener("scroll", onScroll);
  }, [heads, scrollRef]);
  if (heads.length === 0) return null;
  return (
    <nav aria-label="In this document" className="flex flex-col gap-1">
      <p className="m-0 text-xs font-semibold text-fg">In this document</p>
      {heads.map((h, i) => (
        <button
          key={i}
          type="button"
          data-outline-link
          aria-current={i === current ? "location" : undefined}
          onClick={() => h.el.scrollIntoView({ block: "start" })}
          className={`cursor-pointer truncate rounded-sm border-0 bg-transparent px-2 py-1 text-left text-xs ${
            i === current ? "bg-accent-soft font-semibold text-accent-fg" : "text-muted hover:text-fg"
          }`}
        >
          {h.text}
        </button>
      ))}
    </nav>
  );
}

const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";

// VD6: the option text up to its first full stop, or 40 characters at a word boundary.
export function shortName(text: string): string {
  const head = text.split(/\.(?:\s|$)/)[0].trim();
  const first = head.length >= 3 ? head : text.trim(); // "e.g. …" or ". …" falls back to the whole text
  if (first.length <= 40) return first;
  const cut = first.slice(0, 40);
  const at = cut.lastIndexOf(" ");
  return at > 0 ? cut.slice(0, at) : cut;
}

// VD12: every line with "◀" is tinted, and the line directly above/below it when that line
// starts a box edge (┌ └ │). The words stay as they are.
export function tintedLines(flow: string): { text: string; tint: boolean }[] {
  const lines = flow.split("\n");
  const tint = lines.map((l) => l.includes("◀"));
  const box = (l: string | undefined) => !!l && /^[┌└│]/.test(l.trimStart());
  lines.forEach((l, i) => {
    if (!l.includes("◀")) return;
    if (box(lines[i - 1])) tint[i - 1] = true;
    if (box(lines[i + 1])) tint[i + 1] = true;
  });
  return lines.map((text, i) => ({ text, tint: tint[i] }));
}

type Viewed = number | "own" | "ai"; // an option index, or one of the two quiet rows

const ROW_BASE =
  "relative flex w-full items-start gap-3 rounded-md border px-3 py-2.5 text-left text-[15px] leading-snug";
const FLOW_FONT = "clamp(10px, calc((100vw - 64px) / 48 / 0.602), 13.5px)";

export default function DecisionPanel({
  item,
  drafts,
  setDrafts,
  folded,
  body,
  waitingNote,
  footerExtra,
  signoff,
  subtitle,
  onClose,
  onSent,
}: {
  item: RequestFlowItem;
  /** Draft answers per approval id, kept by the page so Later keeps them (VD20). */
  drafts: Record<string, string[]>;
  setDrafts: (update: (current: Record<string, string[]>) => Record<string, string[]>) => void;
  /** Earlier learnings, the unsigned brief lead and the brief log — folded at the bottom. */
  folded?: ReactNode;
  /** The item's own content when it is not a question thread (a sign-off, or another gate). */
  body?: ReactNode;
  /** Shown in the footer when the viewer cannot act (VD13). */
  waitingNote?: ReactNode;
  footerExtra?: ReactNode;
  /** A sign-off's two columns (unit U54, VD10): the document, the rail, a phone summary line and the verbs. */
  signoff?: (ctx: { docRef: RefObject<HTMLDivElement | null>; phone: boolean }) => SignoffParts;
  /** ADR 0221 VD4: the stage this item holds up, kept from the old pop-up header. */
  subtitle?: string;
  onClose: () => void;
  onSent: () => void;
}) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const docRef = useRef<HTMLDivElement>(null);
  const phone = usePhone();
  const parts = item.kind === "signoff" && signoff ? signoff({ docRef, phone }) : null;
  const toast = useToast();
  const thread = item.kind === "question" ? parseQuestionThread(item.approval.patch_data) : [];
  const isThread = thread.length > 0 && item.kind === "question";
  const approvalId = item.kind === "question" ? item.approval.id : item.id;
  const total = thread.length;

  const [qi, setQi] = useState(0);
  const [viewed, setViewed] = useState<Viewed[]>(() => thread.map(() => 0));
  const [ownOpen, setOwnOpen] = useState<boolean[]>(() =>
    thread.map((q, i) => {
      const a = drafts[approvalId]?.[i] ?? "";
      return a.trim() !== "" && a !== AI_DECISION.buttonAnswer && !q.options.some((o) => o.text === a);
    }),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const rowRefs = useRef<(HTMLElement | null)[]>([]);
  // Words typed in "Write my own answer" survive a click on an option (and come back on reopen).
  const ownStash = useRef<Record<number, string>>({});
  // Which option row was picked — two options may share one text, so the text alone cannot say.
  const [picked, setPicked] = useState<Record<number, number>>({});

  const answers = thread.map((_, i) => drafts[approvalId]?.[i] ?? "");
  const canAct = item.canAct && (item.kind === "signoff" || !item.approval.resolved_at);
  const answered = answers.filter((a) => a.trim() !== "").length;

  function setAnswer(i: number, value: string) {
    setDrafts((cur) => {
      const next = [...(cur[approvalId] ?? thread.map(() => ""))];
      next[i] = value;
      return { ...cur, [approvalId]: next };
    });
  }
  function setView(i: number, v: Viewed) {
    setViewed((cur) => cur.map((x, j) => (j === i ? v : x)));
  }

  useEffect(() => {
    dialogRef.current?.focus();
  }, []);

  const q = isThread ? thread[qi] : undefined;
  const hasFlow = !!q?.options.some((o) => o.flow);
  const rowCount = q ? q.options.length + 2 : 0; // options + own + ai
  const viewIdx = (v: Viewed) => (v === "own" ? q!.options.length : v === "ai" ? q!.options.length + 1 : v);
  const idxToViewed = (n: number): Viewed => (!q || n < q.options.length ? n : n === q.options.length ? "own" : "ai");

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === "Escape") {
      e.stopPropagation();
      // A first Esc in a text box with words in it only leaves the box, so a typed reason or answer is not lost.
      const el = e.target as HTMLTextAreaElement;
      if ((el.tagName === "TEXTAREA" || el.tagName === "INPUT") && el.value) {
        el.blur();
        dialogRef.current?.focus();
        return;
      }
      onClose();
      return;
    }
    if (e.key === "Tab") {
      const nodes = Array.from(
        dialogRef.current?.querySelectorAll<HTMLElement>(
          'a[href],button:not([disabled]),textarea:not([disabled]),input:not([disabled]),select:not([disabled]),[tabindex="0"]',
        ) ?? [],
      ).filter((n) => n.offsetParent !== null);
      if (nodes.length === 0) return;
      const first = nodes[0];
      const last = nodes[nodes.length - 1];
      const active = document.activeElement;
      if (e.shiftKey && (active === first || active === dialogRef.current)) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && active === last) {
        e.preventDefault();
        first.focus();
      }
      return;
    }
    if (!q) return;
    // VD7: both key sets are ignored while the person is typing.
    const tag = (e.target as HTMLElement).tagName;
    if (tag === "TEXTAREA" || tag === "INPUT" || tag === "SELECT") return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const cur = viewIdx(viewed[qi]);
      const next = Math.min(rowCount - 1, Math.max(0, cur + (e.key === "ArrowDown" ? 1 : -1)));
      setView(qi, idxToViewed(next));
      rowRefs.current[next]?.focus();
      return;
    }
    const t = e.target as HTMLElement;
    const onRows = t === dialogRef.current || t.hasAttribute("data-option") || t.hasAttribute("data-quiet");
    if (/^[1-9]$/.test(e.key) && canAct && onRows) {
      const n = Number(e.key) - 1;
      if (n < q.options.length) {
        e.preventDefault();
        choose(n);
      }
    }
  }

  function stashOwn() {
    const a = answers[qi];
    if (ownOpen[qi] && a.trim() && a !== AI_DECISION.buttonAnswer && !q?.options.some((o) => o.text === a)) ownStash.current[qi] = a;
  }
  function choose(n: number) {
    if (!canAct || !q) return;
    stashOwn();
    setPicked((cur) => ({ ...cur, [qi]: n }));
    setAnswer(qi, q.options[n].text); // verbatim — the server matches it exactly (answer_sources)
    setOwnOpen((cur) => cur.map((x, j) => (j === qi ? false : x)));
    setView(qi, n);
  }
  function chooseAi() {
    if (!canAct) return;
    stashOwn();
    setAnswer(qi, AI_DECISION.buttonAnswer);
    setOwnOpen((cur) => cur.map((x, j) => (j === qi ? false : x)));
    setView(qi, "ai");
  }
  function openOwn() {
    if (!canAct || !q) return;
    setOwnOpen((cur) => cur.map((x, j) => (j === qi ? true : x)));
    setView(qi, "own");
    const a = answers[qi];
    if (a === AI_DECISION.buttonAnswer || q.options.some((o) => o.text === a)) setAnswer(qi, ownStash.current[qi] ?? "");
  }

  async function send() {
    if (!canAct || busy || item.kind !== "question") return;
    setBusy(true);
    setError(null);
    try {
      await resolveDecision(item.approval.id, "approve", { answers });
      toast(DECISION.approve.label, "success");
      setDrafts((cur) => {
        const { [approvalId]: _gone, ...rest } = cur;
        return rest;
      });
      onSent();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const wide = !isThread ? "min-[768px]:max-w-[960px]" : hasFlow ? "min-[768px]:max-w-[1000px]" : "min-[768px]:max-w-[640px]";
  const titleId = `panel-title-${item.id}`;
  const v = q ? viewed[qi] : 0;
  const viewedOpt = q && typeof v === "number" ? q.options[v] : undefined;
  const maxLines = q ? Math.max(1, ...q.options.map((o) => (o.flow ? o.flow.split("\n").length : 0))) : 1;
  const letter = typeof v === "number" ? LETTERS[v] : "";
  const pickedIdx = q ? picked[qi] : undefined;
  const chosenIdx =
    q && pickedIdx !== undefined && q.options[pickedIdx]?.text === answers[qi]
      ? pickedIdx
      : q
        ? q.options.findIndex((o) => o.text === answers[qi])
        : -1;
  const label =
    viewedOpt && q
      ? chosenIdx === v && !!answers[qi]
        ? `You picked ${letter}: ${shortName(viewedOpt.text)} · your answer`
        : `If you pick ${letter}: ${shortName(viewedOpt.text)}`
      : "";
  const lastQ = qi === total - 1;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-0 min-[768px]:p-6">
      {/* VD14: a click on the dimmed page does nothing — only Later, ✕ and Esc close it. */}
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        onKeyDown={onKeyDown}
        className={`flex h-full w-full flex-col overflow-hidden bg-surface text-fg shadow-3 outline-none ${parts ? "min-[768px]:h-[90vh]" : "min-[768px]:h-auto"} min-[768px]:max-h-[90vh] min-[768px]:rounded-lg min-[768px]:border min-[768px]:border-border ${wide}`}
      >
        <div className={`flex min-h-0 flex-1 flex-col ${parts ? "" : "overflow-y-auto"}`} data-panel-scroll={parts ? undefined : ""}>
          <div className="flex items-start justify-between gap-3 px-5 pt-4 min-[768px]:sticky min-[768px]:top-0 min-[768px]:z-20 min-[768px]:border-b min-[768px]:border-border min-[768px]:bg-surface min-[768px]:pb-3">
            {parts ? (
              <h2 id={titleId} className="m-0 text-sm font-semibold text-fg">
                {item.label}
              </h2>
            ) : (
              <p className="m-0 text-xs font-medium text-muted">{item.label}</p>
            )}
            {subtitle && <p className="m-0 flex-1 text-xs text-muted">· About: {subtitle}</p>}
            <div className="-mt-1 hidden min-[768px]:block">
              <Button variant="ghost" size="icon" aria-label="Close" onClick={onClose}>
                <X className="size-4" aria-hidden />
              </Button>
            </div>
          </div>

          {parts ? (
            <div className="flex min-h-0 flex-1 flex-col min-[768px]:flex-row">
              {phone && (
                <div className="border-b border-border px-5 py-2 text-xs text-muted" data-rail-summary>
                  {parts.summary}
                </div>
              )}
              <div ref={docRef} data-doc-scroll className="min-h-0 flex-1 overflow-y-auto px-5 py-4 text-sm leading-relaxed">
                {parts.doc}
              </div>
              {!phone && (
                <aside
                  data-rail-scroll
                  aria-label="Sign-off summary"
                  className="flex min-h-0 w-[300px] shrink-0 flex-col gap-4 overflow-y-auto border-l border-border bg-surface-sunken px-4 py-4"
                >
                  {parts.rail}
                </aside>
              )}
            </div>
          ) : isThread && q ? (
            <div className="flex flex-col gap-4 px-5 py-4">
              <h2 id={titleId} className="m-0 whitespace-pre-wrap text-lg font-semibold leading-snug">
                {total > 1 && <span className="mr-1 text-muted">{qi + 1}.</span>}
                {q.question}
              </h2>
              {q.whyBlocks && <p className="m-0 whitespace-pre-wrap text-sm text-muted" data-why-blocks>{SPEC_DECISION_WHY(q.whyBlocks)}</p>}
              <div className={hasFlow ? "grid gap-4 min-[900px]:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]" : "grid gap-4"}>
                {hasFlow && (
                  <div className="sticky top-0 z-10 order-first -mx-5 bg-surface px-5 pb-2 pt-1 min-[900px]:static min-[900px]:order-last min-[900px]:mx-0 min-[900px]:p-0">
                    <DiagramColumn
                      q={q}
                      v={v}
                      label={label}
                      maxLines={maxLines}
                      viewedOpt={viewedOpt}
                    />
                  </div>
                )}
                <div className="flex flex-col gap-2" role="list" aria-label="Options">
                  {q.options.map((opt, j) => {
                    const isChosen = chosenIdx === j && !!answers[qi];
                    const isViewed = v === j;
                    const cls = `${ROW_BASE} ${
                      isChosen ? "border-accent bg-accent text-on-accent" : isViewed ? "border-accent bg-surface text-fg ring-2 ring-accent" : "border-border-strong bg-surface text-fg"
                    }`;
                    const inner = (
                      <>
                        <span className={`mt-0.5 inline-flex size-6 shrink-0 items-center justify-center rounded-sm text-xs font-semibold ${isChosen ? "bg-on-accent text-accent" : "bg-surface-sunken text-muted"}`}>
                          {isChosen ? <Check className="size-3.5" aria-hidden /> : LETTERS[j]}
                        </span>
                        <span className="min-w-0 flex-1 whitespace-pre-wrap">{opt.text}</span>
                        {opt.recommended && (
                          <span className={`inline-flex shrink-0 items-center gap-1 text-xs font-medium ${isChosen ? "text-on-accent" : "text-accent-fg"}`}>
                            <Star className="size-3" aria-hidden />
                            {humaniseKey(AGENT_OPTIONS.recommendedTag)}
                          </span>
                        )}
                      </>
                    );
                    return canAct ? (
                      <button
                        key={j}
                        type="button"
                        data-option={j}
                        ref={(el) => {
                          rowRefs.current[j] = el;
                        }}
                        aria-pressed={isChosen}
                        className={`${cls} cursor-pointer`}
                        onFocus={() => setView(qi, j)}
                        onClick={() => choose(j)}
                      >
                        {inner}
                      </button>
                    ) : (
                      // VD13: a viewer who cannot act can look but not choose — so no button.
                      <div
                        key={j}
                        role="listitem"
                        tabIndex={0}
                        data-option={j}
                        ref={(el) => {
                          rowRefs.current[j] = el;
                        }}
                        className={cls}
                        onFocus={() => setView(qi, j)}
                        onClick={() => setView(qi, j)}
                      >
                        {inner}
                      </div>
                    );
                  })}
                  <QuietRow
                    kind="own"
                    index={q.options.length}
                    text="Write my own answer"
                    viewed={v === "own"}
                    chosen={ownOpen[qi] && answers[qi].trim() !== ""}
                    canAct={canAct}
                    setRef={(el) => {
                      rowRefs.current[q.options.length] = el;
                    }}
                    onView={() => setView(qi, "own")}
                    onPick={openOwn}
                  />
                  {ownOpen[qi] && canAct && (
                    <textarea
                      aria-label="Your answer"
                      rows={3}
                      autoFocus
                      placeholder="Your answer"
                      className="w-full resize-y rounded-sm border border-border-strong bg-surface px-3 py-2 font-sans text-sm leading-normal text-fg outline-none placeholder:text-faint focus:border-accent focus:ring-2 focus:ring-accent-soft"
                      value={answers[qi]}
                      onChange={(e) => setAnswer(qi, e.target.value)}
                    />
                  )}
                  <QuietRow
                    kind="ai"
                    index={q.options.length + 1}
                    text={AI_DECISION.button}
                    viewed={v === "ai"}
                    chosen={answers[qi] === AI_DECISION.buttonAnswer}
                    canAct={canAct}
                    setRef={(el) => {
                      rowRefs.current[q.options.length + 1] = el;
                    }}
                    onView={() => setView(qi, "ai")}
                    onPick={chooseAi}
                  />
                </div>
              </div>
              {folded && (
                <details className="rounded-md border border-border px-3 py-2 text-sm">
                  <summary className="cursor-pointer text-xs font-medium text-muted">Earlier context for this question</summary>
                  <div className="mt-2 flex flex-col gap-2">{folded}</div>
                </details>
              )}
            </div>
          ) : (
            <div className="flex flex-col gap-3 px-5 py-4 text-sm leading-relaxed">
              <h2 id={titleId} className="m-0 text-lg font-semibold">
                {item.label}
              </h2>
              {body}
            </div>
          )}
        </div>

        <footer className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 border-t border-border bg-surface px-5 py-3">
          <Button variant="ghost" onClick={onClose}>
            Later
          </Button>
          {footerExtra}
          {isThread && (
            <>
              <div className="flex items-center gap-1.5" role="group" aria-label="Questions">
                {thread.map((_, i) => (
                  <button
                    key={i}
                    type="button"
                    aria-label={`Question ${i + 1}`}
                    aria-current={i === qi}
                    onClick={() => setQi(i)}
                    className={`size-2.5 cursor-pointer rounded-full border ${
                      i === qi ? "border-accent bg-accent" : answers[i].trim() ? "border-accent bg-accent-soft" : "border-border-strong bg-surface"
                    }`}
                  />
                ))}
              </div>
              <span className="text-xs text-muted">
                Question {qi + 1} of {total} · Answered {answered} of {total}
              </span>
              <span className="hidden text-xs text-faint min-[1024px]:inline">↑↓ view · 1–{q?.options.length ?? 0} choose</span>
            </>
          )}
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {parts && phone && parts.actions}
            {(isThread || parts) && !canAct && waitingNote}
            {error && (
              <span role="alert" className="text-xs text-danger">
                {error}
              </span>
            )}
            {isThread && (
              <>
                <Button variant="secondary" disabled={qi === 0} onClick={() => setQi((x) => Math.max(0, x - 1))}>
                  Back
                </Button>
                {!lastQ && (
                  <Button variant="secondary" onClick={() => setQi((x) => Math.min(total - 1, x + 1))}>
                    Next
                  </Button>
                )}
                {canAct && (
                  <Button variant="success" loading={busy} disabled={busy || answered < total} onClick={send}>
                    Send {total} {total === 1 ? "answer" : "answers"}
                  </Button>
                )}
              </>
            )}
          </div>
        </footer>
      </div>
    </div>
  );
}

function QuietRow({
  kind,
  index,
  text,
  viewed,
  chosen,
  canAct,
  setRef,
  onView,
  onPick,
}: {
  kind: "own" | "ai";
  index: number;
  text: string;
  viewed: boolean;
  chosen: boolean;
  canAct: boolean;
  setRef: (el: HTMLElement | null) => void;
  onView: () => void;
  onPick: () => void;
}) {
  const cls = `flex w-full items-center gap-2 rounded-md border px-3 py-2 text-left text-sm ${
    chosen ? "border-accent bg-accent text-on-accent" : viewed ? "border-accent ring-2 ring-accent text-fg" : "border-border text-muted"
  }`;
  return canAct ? (
    <button type="button" data-quiet={kind} data-row={index} ref={setRef} className={`${cls} cursor-pointer`} onFocus={onView} onClick={onPick}>
      {chosen && <Check className="size-3.5" aria-hidden />}
      {text}
    </button>
  ) : (
    <div role="listitem" tabIndex={0} data-quiet={kind} data-row={index} ref={setRef} className={cls} onFocus={onView} onClick={onView}>
      {text}
    </div>
  );
}

function DiagramColumn({
  q,
  v,
  label,
  maxLines,
  viewedOpt,
}: {
  q: PanelQuestion;
  v: Viewed;
  label: string;
  maxLines: number;
  viewedOpt: PanelOption | undefined;
}) {
  void q;
  return (
    <div className="flex flex-col gap-2">
      <p className="m-0 text-xs font-semibold text-fg" aria-live="polite" data-diagram-label>
        {viewedOpt ? label : v === "own" ? "Your own words" : "The AI decides"}
      </p>
      {viewedOpt?.flow ? (
        <pre
          data-diagram-box
          className="m-0 overflow-auto rounded-md border border-border bg-surface-sunken p-3 font-mono"
          style={{ whiteSpace: "pre", fontSize: FLOW_FONT, lineHeight: 1.12, minHeight: `calc(${maxLines} * 1.12em + 1.5rem)` }}
        >
          {tintedLines(viewedOpt.flow).map((l, i, all) => (
            <span key={i} className={`block ${l.tint ? "flow-hl bg-accent-soft text-accent-fg" : ""}`}>
              {l.text}
              {i < all.length - 1 ? "\n" : ""}
            </span>
          ))}
        </pre>
      ) : (
        <div
          data-diagram-box
          className="flex items-center justify-center rounded-md border border-dashed border-border bg-surface-sunken p-3 text-center text-sm text-muted"
          style={{ minHeight: `calc(${maxLines} * 1.12em + 1.5rem)` }}
        >
          {viewedOpt
            ? "No diagram for this option"
            : v === "own"
              ? "Your own words — no diagram"
              : "The AI picks, and the run records it was left to the AI"}
        </div>
      )}
      {viewedOpt?.users && (
        <p className="m-0 text-xs text-muted">
          <span className="font-semibold text-fg">Users:</span> {viewedOpt.users}
        </p>
      )}
      {viewedOpt?.trade_off && (
        <p className="m-0 text-xs text-muted">
          <span className="font-semibold text-fg">Trade-off:</span> {viewedOpt.trade_off}
        </p>
      )}
    </div>
  );
}
