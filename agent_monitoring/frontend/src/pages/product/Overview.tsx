import { ArrowRight, BookOpen, CheckCircle2, Lightbulb } from "lucide-react";
import type { BaselineSectionRow } from "../../api";
import type { Approval, ProductQuestion } from "../../types";
import type { StageKey, UnderstandingJourney } from "../understanding";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { NOTE_SECTIONS, NoteBox, SectionText, codeCheckedLine, sectionLabel, sectionState, waitingOnSomeoneElse } from "./sections";
import { useIdentity } from "../../identity";
import { AuditReport } from "./AuditReport";
import { DeploymentSection } from "./DeploymentSection";
import { STAGE_MARKER } from "./steps";
import { CARD, CARD_BODY, CARD_FOOT, CARD_HEAD, CARD_TITLE, LINE } from "./ui";

// How many drafted sections Overview reads the text of. Each is one call to the existing
// `GET /products/{id}/baseline/{section}`; the rest show their state and a link.
const TEXT_READS = 3;

export type ProductTab = "overview" | "setup" | "repos" | "repo-docs" | "writeup" | "features" | "connections";

// Which drafted sections get their text read: the three a person can suggest changes to
// first (ADR 0145 §2), then the rest in section order.
function textSections(rows: BaselineSectionRow[]): Set<string> {
  const ordered = [...rows].sort(
    (a, b) =>
      Number(!NOTE_SECTIONS.has(a.arc42_section)) - Number(!NOTE_SECTIONS.has(b.arc42_section)) ||
      a.arc42_section.localeCompare(b.arc42_section),
  );
  return new Set(ordered.slice(0, TEXT_READS).map((r) => r.arc42_section));
}

function NextStepCard({
  journey,
  onOpenStep,
  onOpenTab,
}: {
  journey: UnderstandingJourney;
  onOpenStep: (key: StageKey) => void;
  onOpenTab: (tab: ProductTab) => void;
}) {
  const index = journey.stages.findIndex((s) => s.key === journey.openStep);
  const stage = index >= 0 ? journey.stages[index] : null;
  const allDone = journey.stages.every((s) => s.state === "done");
  if (!stage) {
    return (
      // Icon and text share one group so the text can never be squeezed between the icon
      // and the button (a phone-width flex row starves a flex-1 column): the button wraps
      // to its own full-width line below 640px instead.
      <section className={`${CARD} flex flex-wrap items-center gap-4 p-5`}>
        <div className="flex min-w-0 flex-1 items-center gap-4 max-sm:basis-full">
          <span className="grid size-10 shrink-0 place-items-center rounded-md bg-success-soft text-success" aria-hidden>
            <CheckCircle2 className="size-5" />
          </span>
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <h2 className={CARD_TITLE}>{allDone ? "All five steps are done" : "Nothing to do right now"}</h2>
            <p className={LINE}>
              {allDone ? "Everything we know about your product is written and signed." : "The next step is waiting on something earlier."}
            </p>
          </div>
        </div>
        <Button className="max-sm:w-full" onClick={() => onOpenTab(allDone ? "writeup" : "setup")}>
          {allDone ? "Read the full write-up" : "Open setup"}
          <ArrowRight className="size-4" aria-hidden />
        </Button>
      </section>
    );
  }
  const marker = STAGE_MARKER[stage.state];
  const Icon = marker.icon;
  return (
    <section className={`${CARD} flex flex-wrap items-center gap-4 p-5`}>
      <div className="flex min-w-0 flex-1 items-center gap-4 max-sm:basis-full">
        <span className="grid size-10 shrink-0 place-items-center rounded-md bg-accent-soft text-accent-fg" aria-hidden>
          <Icon className="size-5" />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="text-xs font-medium text-muted">
            Next · step {index + 1} of {journey.stages.length} · {marker.word}
          </span>
          <h2 className={CARD_TITLE}>{stage.label}</h2>
          <p className={LINE}>{stage.detail}</p>
        </div>
      </div>
      <Button className="max-sm:w-full" onClick={() => onOpenStep(stage.key)}>
        Open this step
        <ArrowRight className="size-4" aria-hidden />
      </Button>
    </section>
  );
}

function KnownSectionCard({
  row,
  gate,
  productId,
  withText,
  isAdmin,
  currentUserId,
  nameFor,
  notes,
  onNotesChanged,
  onOpenSignoff,
  onOpenWriteUp,
}: {
  row: BaselineSectionRow;
  gate: Approval | undefined;
  productId: string;
  withText: boolean;
  isAdmin: boolean;
  currentUserId: string | null;
  nameFor: (userId: string) => string;
  notes: ProductQuestion[];
  onNotesChanged: () => Promise<void>;
  onOpenSignoff: () => void;
  onOpenWriteUp: () => void;
}) {
  const state = sectionState(row, gate);
  // The sign-off entry only where the viewer can act on it — the same rule step 5 uses.
  const canSign = !!gate && !waitingOnSomeoneElse(gate, isAdmin, currentUserId);
  return (
    <article className={`${CARD} flex flex-col`}>
      <header className={CARD_HEAD}>
        <h3 className={`${CARD_TITLE} flex-1`}>{sectionLabel(row.arc42_section)}</h3>
        <Badge tone={state.tone}>{state.word}</Badge>
      </header>
      <div className={`${CARD_BODY} flex-1`}>
        <p className="m-0 text-xs text-muted">{codeCheckedLine(row)}</p>
        {withText ? (
          <SectionText productId={productId} arc42Section={row.arc42_section} />
        ) : (
          <Button variant="link" size="sm" className="self-start" onClick={onOpenWriteUp}>
            <BookOpen className="size-3.5" aria-hidden />
            Read it in the full write-up
          </Button>
        )}
        {NOTE_SECTIONS.has(row.arc42_section) && (
          <NoteBox
            productId={productId}
            section={row.arc42_section}
            notes={notes}
            nameFor={nameFor}
            onChanged={onNotesChanged}
          />
        )}
      </div>
      {canSign && (
        <footer className={CARD_FOOT}>
          <span className="flex-1 text-xs text-muted">This section is waiting for your sign-off.</span>
          <Button size="sm" onClick={onOpenSignoff}>
            Review and sign
            <ArrowRight className="size-3.5" aria-hidden />
          </Button>
        </footer>
      )}
    </article>
  );
}

// The Overview tab (ADR 0164 §2): what we know about the product comes first. Journey
// state is `understanding.ts`'s derivation, computed once by the page and passed in —
// never re-derived here. Reads only what the page already has, plus at most three section
// texts through the existing section route.
export function Overview({
  journey,
  baseline,
  baselineError,
  productId,
  openGates,
  isAdmin,
  currentUserId,
  nameFor,
  notesBySection,
  onNotesChanged,
  onOpenStep,
  onOpenTab,
}: {
  journey: UnderstandingJourney;
  baseline: BaselineSectionRow[] | null;
  baselineError: unknown;
  productId: string | null;
  openGates: Map<string, Approval>;
  isAdmin: boolean;
  currentUserId: string | null;
  nameFor: (userId: string) => string;
  notesBySection: Map<string, ProductQuestion[]>;
  onNotesChanged: () => Promise<void>;
  onOpenStep: (key: StageKey) => void;
  onOpenTab: (tab: ProductTab) => void;
}) {
  const orgId = useIdentity().org_id;
  const done = journey.stages.filter((s) => s.state === "done").length;
  const withText = baseline ? textSections(baseline) : new Set<string>();
  const rows = baseline
    ? [...baseline].sort((a, b) => Number(!withText.has(a.arc42_section)) - Number(!withText.has(b.arc42_section)))
    : [];

  return (
    <div className="flex flex-col gap-5">
      <p className="m-0 text-sm text-muted">
        <span className="font-semibold text-fg tabular-nums">
          {done} of {journey.stages.length}
        </span>{" "}
        steps done
        {baseline && !baselineError && (
          <>
            {" · "}
            <span className="font-semibold text-fg tabular-nums">{baseline.length} of 12</span> sections drafted
          </>
        )}
      </p>

      <NextStepCard journey={journey} onOpenStep={onOpenStep} onOpenTab={onOpenTab} />

      <section className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Lightbulb className="size-4 text-muted" aria-hidden />
          <h2 className="m-0 flex-1 text-lg font-semibold text-fg">What we know about your product</h2>
          {baseline && baseline.length > 0 && (
            <Button variant="ghost" size="sm" onClick={() => onOpenTab("writeup")}>
              All twelve sections
              <ArrowRight className="size-3.5" aria-hidden />
            </Button>
          )}
        </div>
        {baselineError ? (
          <ErrorState error={baselineError} />
        ) : !baseline || !productId ? (
          <Loading />
        ) : rows.length === 0 ? (
          <p className={`${CARD} m-0 px-5 py-4 text-sm text-muted`}>
            Nothing is written yet. We write it once your code is read and your questions are answered.
          </p>
        ) : (
          <div className="grid items-start gap-4 xl:grid-cols-2">
            {rows.map((row) => (
              <KnownSectionCard
                key={row.id}
                row={row}
                gate={openGates.get(row.id)}
                productId={productId}
                withText={withText.has(row.arc42_section)}
                isAdmin={isAdmin}
                currentUserId={currentUserId}
                nameFor={nameFor}
                notes={notesBySection.get(row.arc42_section) ?? []}
                onNotesChanged={onNotesChanged}
                onOpenSignoff={() => onOpenStep("signoff")}
                onOpenWriteUp={() => onOpenTab("writeup")}
              />
            ))}
          </div>
        )}
      </section>

      {productId && (
        <DeploymentSection
          orgId={orgId}
          productId={productId}
          row={baseline?.find((r) => r.arc42_section === "07")}
          isAdmin={isAdmin}
        />
      )}
      {productId && <AuditReport orgId={orgId} productId={productId} isAdmin={isAdmin} />}
    </div>
  );
}
