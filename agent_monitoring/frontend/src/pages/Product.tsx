// Product location (unit U1, ADR 0129): what the platform has learned about the product,
// which is org-scoped (one product per org, ADR 0077) — not filed under Settings, and not
// repeated per connected repo (VD3). Same for every member; no role or persona branch here —
// admin-only controls are hidden or disabled by permission, never re-laid out by role.
//
// ADR 0164 re-lays the page as four views — Overview · Setup · Full write-up · Connections
// — kept in the URL (`?tab=`, plus `?step=` for Setup's open step). The five steps
// (ADR 0145 §1) keep their names, order, word states and their derivation in
// `understanding.ts`; they are Setup's stepper now, not the whole page. Every read below
// already existed: no new API field, route or migration (spec phase-b/43 Review Note 9).
//
// The parts of the page live in `./product/`: the steps' bodies, the parts tree, the
// questions, the section lists, the write-up and the connections.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AlertTriangle, ArrowRight, Pencil } from "lucide-react";
import {
  answerProductQuestion,
  ensureOrgProductProfile,
  fetchApprovals,
  fetchJob,
  fetchOnboarding,
  fetchOntology,
  fetchOrgMembers,
  fetchProductBaseline,
  fetchProductProfile,
  fetchProductQuestions,
  fetchProductBlocks,
  fetchProductSeams,
  fetchProfileCompleteness,
  fetchRepoConnections,
  fetchRuntimeConfig,
  openSectionRatification,
  postProfileAnswer,
  reindexRepo,
  renameProduct,
  startGithubInstall,
  startOnboarding,
  startUnderstanding,
  type BaselineSectionRow,
  type ProductBlock,
  type ProductSeam,
} from "../api";
import { useIdentity } from "../identity";
import { memberName, membersById } from "../members";
import type {
  Approval,
  OnboardingChecklist,
  Ontology,
  OntologyField,
  OrgMember,
  PartItem,
  ProductProfile,
  ProductQuestion,
  ProfileAnswer,
  ProfileCompleteness,
  RepoConnection,
  RuntimeConfig,
} from "../types";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { INPUT } from "../components/card-parts";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import { useLiveRead } from "../hooks/useLiveRead";
import { BenchmarkPanel } from "./product/BenchmarkPanel";
import { LogsPanel } from "./product/LogsPanel";
import { ConnectionsBetweenParts, StartFresh } from "./product/connections";
import { Overview, type ProductTab } from "./product/Overview";
import { parseAnswerValue, ProductPartsTree } from "./product/PartsTree";
import { MOMENT_RANK, ProductQuestions } from "./product/questions";
import { CodeChangedBanner, RerunUnderstanding, YourRepos } from "./product/repos";
import { RepoDocsTab } from "./product/RepoDocs";
import { Repositories } from "./product/Repositories";
import { SECTION_OWNERSHIP } from "./product/sectionOwnership";
import { ArchitectureDescription, SectionSignoffList } from "./product/sections";
import { StepAction, Stepper } from "./product/steps";
import { CARD, CARD_BODY, CARD_FOOT, CARD_HEAD, CARD_TITLE, LINE, WARN } from "./product/ui";
import { WriteUp } from "./product/WriteUp";
import { autoProposalKeys, deriveUnderstandingStage, openSectionGates, type StageKey } from "./understanding";

const TABS: { key: ProductTab; label: string }[] = [
  { key: "overview", label: "Overview" },
  { key: "setup", label: "Setup" },
  { key: "repos", label: "Repositories" },
  { key: "repo-docs", label: "Repo docs" },
  { key: "writeup", label: "Full write-up" },
  { key: "features", label: "Features" },
  { key: "connections", label: "Connections" },
];
const STEP_KEYS: StageKey[] = ["connect", "read", "answer", "review", "signoff"];

export default function Product() {
  const identity = useIdentity();
  const orgId = identity.org_id;
  const isAdmin = identity.role === "admin";
  // ADR 0164: the view and Setup's open step live in the URL, so a link from Home or the
  // Inbox lands on the right place (`?tab=setup&step=signoff`).
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab");
  const tab: ProductTab = TABS.some((t) => t.key === tabParam) ? (tabParam as ProductTab) : "overview";
  const stepParam = searchParams.get("step");
  // unit U5 (VD4): the step a person opened by hand overrides the derivation's own
  // `openStep` (the first step neither `done` nor `blocked`) until they open another.
  const manualOpen = STEP_KEYS.includes(stepParam as StageKey) ? (stepParam as StageKey) : null;
  const [productId, setProductId] = useState<string | null>(null);
  const [profile, setProfile] = useState<ProductProfile | null>(null);
  const [repos, setRepos] = useState<RepoConnection[]>([]);
  // Only a read that *succeeded* empty may show the connect-first state (the same rule as
  // Home's setup card) — a failed or pending read never claims zero repositories.
  const [reposLoaded, setReposLoaded] = useState(false);
  // unit U3 (`tasks/05` Steps 2/3): the whole runtime config, not just the install id —
  // `repos` readiness and the two banner fields ride on the same payload (VD2/VD14), and
  // the SPA never recomputes any of them.
  const [runtimeConfig, setRuntimeConfig] = useState<RuntimeConfig | null>(null);
  const [onboarding, setOnboarding] = useState<Record<string, OnboardingChecklist | undefined>>({});
  const [completeness, setCompleteness] = useState<ProfileCompleteness | null>(null);
  const [answers, setAnswers] = useState<ProfileAnswer[]>([]);
  // ADR 0155: the authored ontology, read once for its field labels and `critical` flags —
  // the one source for the warning's names, never a second hardcoded copy of them.
  // Degrades silently on failure (labels fall back to the raw field key).
  const [ontology, setOntology] = useState<Ontology | null>(null);
  const [baseline, setBaseline] = useState<BaselineSectionRow[] | null>(null);
  const [baselineError, setBaselineError] = useState<unknown>(null);
  const [approvals, setApprovals] = useState<Approval[] | null>(null);
  // D1 (2026-09-17): one error state per read, owned by the panel that renders that read —
  // a failed read never becomes a confident claim ("No open questions."). `members` and
  // `ontology` are deliberately still swallowed: neither failure produces a false statement.
  const [profileError, setProfileError] = useState<unknown>(null);
  const [reposError, setReposError] = useState<unknown>(null);
  const [runtimeError, setRuntimeError] = useState<unknown>(null);
  const [approvalsError, setApprovalsError] = useState<unknown>(null);
  const [questionsError, setQuestionsError] = useState<unknown>(null);
  const [seamsError, setSeamsError] = useState<unknown>(null);
  // Per connection, because one repo's checklist failing says nothing about the others'.
  // `understanding.ts` takes this map too (D5).
  const [onboardingErrors, setOnboardingErrors] = useState<Record<string, unknown>>({});
  const [members, setMembers] = useState<Map<string, OrgMember>>(new Map());
  const [seams, setSeams] = useState<ProductSeam[] | null>(null);
  // Spec phase-b/91 VD7: the parts a caller can be picked from (admins only use them).
  const [blocks, setBlocks] = useState<ProductBlock[]>([]);
  // unit U3 (VD9): the open-question queue. `null` = not read yet.
  const [questions, setQuestions] = useState<ProductQuestion[] | null>(null);
  // unit U5 (VD6/VD9): every question row, any status — the note boxes need answered
  // notes to render and withdraw, and the out-of-date signal needs every answered-or-
  // dismissed row's `answered_at`. Loaded alongside the open queue, never instead of it.
  const [allQuestions, setAllQuestions] = useState<ProductQuestion[] | null>(null);
  const [allQuestionsError, setAllQuestionsError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  // unit U4 (ADR 0142 §6, VD11): the re-run job, polled while `queued`/`running`. Not
  // persisted — a page reload loses it, which the spec accepts (VD12).
  const [understandingJob, setUnderstandingJob] = useState<{ jobId: string; status: string } | null>(null);
  // unit U5 (VD11): which section's text step 5's "Read it" opened in step 4.
  const [openArc42Section, setOpenArc42Section] = useState<string | null>(searchParams.get("section"));
  const stepRefs = useRef<Partial<Record<StageKey, HTMLButtonElement | null>>>({});
  // ADR 0142 §4 skip link: past the tree, to what follows it in step 2's card.
  const afterTreeRef = useRef<HTMLDivElement | null>(null);
  // unit U5 (VD15, ADR 0146 §3): admin-only inline rename.
  const [renameOpen, setRenameOpen] = useState(false);
  const [renameValue, setRenameValue] = useState("");
  const [renameBusy, setRenameBusy] = useState(false);
  const [renameError, setRenameError] = useState<unknown>(null);

  const openTab = useCallback(
    (next: ProductTab) => setSearchParams(next === "overview" ? {} : { tab: next }),
    [setSearchParams],
  );
  const openStep = useCallback(
    (key: StageKey) => setSearchParams({ tab: "setup", step: key }),
    [setSearchParams],
  );

  // The profile-side reads the steps and the answer cards share, re-run after every save.
  const reloadProfile = useCallback(
    async (pid: string) => {
      const [comp, prof] = await Promise.all([
        fetchProfileCompleteness(orgId, pid),
        fetchProductProfile(orgId, pid),
      ]);
      setCompleteness(comp);
      setAnswers(prof.answers ?? []);
    },
    [orgId],
  );

  // Everything the journey is derived from reloads together — one place the page can go
  // stale from — so answering the last question can advance a step in the same breath.
  const reloadJourney = useCallback(
    async (pid: string) => {
      await Promise.all([
        reloadProfile(pid),
        fetchProductBaseline(pid)
          .then((rows) => {
            setBaseline(rows);
            setBaselineError(null);
          })
          .catch(setBaselineError),
        fetchApprovals()
          .then((rows) => {
            setApprovals(rows);
            setApprovalsError(null);
          })
          .catch(setApprovalsError),
        fetchProductBlocks(pid)
          .then(setBlocks)
          .catch(() => setBlocks([])),
        fetchProductSeams(pid)
          .then((rows) => {
            setSeams(rows);
            setSeamsError(null);
          })
          .catch(setSeamsError),
        fetchProductQuestions(pid)
          .then((rows) => {
            setQuestions(rows);
            setQuestionsError(null);
          })
          .catch(setQuestionsError),
        // unit U5 (VD6/VD9): every question, any status — status: null omits the query
        // parameter. Its own error state; a failure here degrades the note boxes and the
        // out-of-date signal, never the open-questions queue above.
        fetchProductQuestions(pid, null)
          .then((rows) => {
            setAllQuestions(rows);
            setAllQuestionsError(null);
          })
          .catch(setAllQuestionsError),
        fetchRuntimeConfig(orgId)
          .then((c) => {
            setRuntimeConfig(c);
            setRuntimeError(null);
          })
          .catch(setRuntimeError),
      ]);
    },
    [orgId, reloadProfile],
  );

  useEffect(() => {
    let cancelled = false;
    setProductId(null);
    setBaseline(null);
    setApprovals(null);
    setQuestions(null);
    setAllQuestions(null);
    setSeams(null);
    setBlocks([]);
    setProfileError(null);
    setReposError(null);
    setReposLoaded(false);
    ensureOrgProductProfile(orgId)
      .then((p) => {
        if (cancelled) return;
        setProductId(p.id);
        setProfile(p);
        return reloadJourney(p.id);
      })
      // Without a product id nothing downstream can even be asked for, so this one is the
      // page's own error, not one panel's.
      .catch((e) => {
        if (!cancelled) setProfileError(e);
      });
    fetchRepoConnections(orgId)
      .then((r) => {
        if (cancelled) return;
        setRepos(r);
        setReposLoaded(true);
      })
      .catch((e) => {
        if (!cancelled) setReposError(e);
      });
    // A failed member read renders user ids instead of names — degraded, never a false
    // statement about the product, so it stays swallowed.
    fetchOrgMembers(orgId)
      .then((list) => {
        if (!cancelled) setMembers(membersById(list));
      })
      .catch(() => undefined);
    fetchOntology(orgId)
      .then((o) => {
        if (!cancelled) setOntology(o);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [orgId, reloadJourney]);

  // `tasks/04` Step 2: each connection's checklist, polled while any of them is queued or
  // running, so a job that has only been enqueued still moves the steps on its own.
  // Rejects when any read failed, so the poll below can back off (ADR 0264 §1).
  const loadOnboarding = useCallback(
    () =>
      Promise.all(
        repos.map((r) =>
          fetchOnboarding(orgId, r.id)
            .then((c) => {
              setOnboarding((prev) => ({ ...prev, [r.id]: c }));
              setOnboardingErrors((prev) => (prev[r.id] == null ? prev : { ...prev, [r.id]: null }));
            })
            .catch((e) => {
              setOnboardingErrors((prev) => ({ ...prev, [r.id]: e }));
              throw e;
            })
        )
      ),
    [orgId, repos]
  );

  useEffect(() => {
    loadOnboarding().catch(() => undefined);
  }, [loadOnboarding]);

  const inFlight = repos.some((r) => {
    const status = onboarding[r.id]?.status;
    return status === "queued" || status === "running";
  });

  // Spec phase-b/99 (ADR 0265; VD6 as amended 2026-10-12): the five steps and the parts tree
  // read this map, so the Product page keeps its own reader — re-read when the stream names
  // one of these repos; ADR 0264 §1's poll only while the stream is down.
  useLiveRead(
    () => {
      if (productId) reloadJourney(productId).catch(() => undefined);
      return loadOnboarding();
    },
    (kind, key) => kind === "repo" && repos.some((r) => r.id === key),
    inFlight,
    2000
  );

  // unit U4 (ADR 0142 §6, VD11), on the stream since spec phase-b/99: stops on a terminal
  // status and on unmount; the journey refetches exactly once, when it finishes. A failed
  // read shows the page's error line instead of being swallowed.
  const understandingJobId = understandingJob?.jobId ?? null;
  useLiveRead(
    () => {
      if (!understandingJobId) return Promise.resolve();
      const jobId = understandingJobId;
      return fetchJob(jobId)
        .then((job) => {
          setUnderstandingJob({ jobId, status: job.status });
          if (job.status === "succeeded" && productId) {
            reloadJourney(productId).catch(() => undefined);
          } else if (job.status === "failed") {
            setActionError(job.error ?? "Understanding failed.");
          }
        })
        .catch((e) => {
          setActionError(e);
          throw e;
        });
    },
    (kind, key) => kind === "job" && key === understandingJobId,
    understandingJob?.status === "queued" || understandingJob?.status === "running",
    2000
  );

  const nameFor = useCallback((userId: string) => memberName(members.get(userId), userId), [members]);

  // ADR 0155: `field_key -> field` from the authored ontology — the one source for a
  // critical field's human name and for whether a question's field is critical.
  const fieldByKey = useMemo(() => {
    const map = new Map<string, OntologyField>();
    for (const cat of ontology?.categories ?? []) {
      for (const f of cat.fields) map.set(f.key, f);
    }
    return map;
  }, [ontology]);
  const criticalFieldName = useCallback((fieldKey: string) => fieldByKey.get(fieldKey)?.label ?? fieldKey, [fieldByKey]);
  const isCriticalField = useCallback(
    (fieldKey: string | null) => !!fieldKey && !!fieldByKey.get(fieldKey)?.critical,
    [fieldByKey],
  );
  const unresolvedCritical = completeness?.unresolved_critical ?? [];

  // ADR 0157 §3/§4: the `auto` proposals that keep step 3 open, joined to the ontology for
  // each field's label and enum options. `autoProposalKeys` is the same derivation
  // `answerWork` counts, so the step's detail and these cards cannot disagree.
  const proposals = useMemo(
    () =>
      autoProposalKeys(completeness, answers).map((key) => ({
        fieldKey: key,
        field: fieldByKey.get(key) ?? null,
        value: parseAnswerValue(answers.find((a) => a.field_key === key)),
      })),
    [completeness, answers, fieldByKey],
  );

  // ADR 0157 §3: Confirm, Change and "I don't know" are all one route — the same
  // `POST /api/profile/answers` every other interview answer uses. Throws so the card that
  // made the call renders the error itself (a member's 403 on `cloud_provider`).
  async function handleAnswerField(fieldKey: string, body: { value?: unknown; unknown?: boolean }): Promise<void> {
    if (!profile) return;
    await postProfileAnswer({ product_profile_id: profile.id, field_key: fieldKey, ...body });
    if (productId) await reloadJourney(productId);
  }

  // unit U5 (ADR 0145 §2, VD6): active (`status === "answered"`) notes, grouped by the
  // section they're on — `evidence` is `arc42_section:NN`. Only `moment === "note"` rows: a
  // person's real answered clarifying question never shows up here.
  const notesBySection = useMemo(() => {
    const map = new Map<string, ProductQuestion[]>();
    for (const q of allQuestions ?? []) {
      if (q.moment !== "note" || q.status !== "answered") continue;
      const section = q.evidence?.split(":")[1];
      if (!section) continue;
      const list = map.get(section) ?? [];
      list.push(q);
      map.set(section, list);
    }
    return map;
  }, [allQuestions]);

  // unit U5 (VD9 follow-up): tells "never interviewed" apart from "just answered every
  // clarifying question, derivation hasn't run yet" when `last_understood_at` is still null
  // in both cases — scoped to interview moments, so a note alone doesn't count.
  const hasAnsweredAny = useMemo(
    () =>
      (allQuestions ?? []).some(
        (q) => q.moment in MOMENT_RANK && (q.status === "answered" || q.status === "dismissed"),
      ),
    [allQuestions],
  );

  // unit U5 (VD9): "your draft is older than your answers" — the newest `answered_at` over
  // every `answered`/`dismissed` question row (a withdrawn note counts: withdrawing is itself
  // a later fact) is later than `last_understood_at`. Never stale before a first run.
  const draftStale = useMemo(() => {
    const lastUnderstoodAt = runtimeConfig?.last_understood_at ?? null;
    if (!lastUnderstoodAt || !allQuestions) return false;
    let newest: string | null = null;
    for (const q of allQuestions) {
      if (q.status !== "answered" && q.status !== "dismissed") continue;
      if (q.answered_at && (!newest || q.answered_at > newest)) newest = q.answered_at;
    }
    return !!newest && newest > lastUnderstoodAt;
  }, [allQuestions, runtimeConfig]);

  // The one derivation of the five steps (ADR 0145 §1) — computed once, here, and passed
  // to Overview and Setup alike, so the two can never disagree.
  const journey = useMemo(
    () =>
      deriveUnderstandingStage({
        repos,
        orgInstallationId: runtimeConfig?.github_installation_id ?? null,
        onboarding,
        completeness,
        answers,
        baseline,
        approvals,
        nameFor,
        openQuestionCount: questions?.length ?? 0,
        checklistErrors: onboardingErrors,
        reposAllRead: runtimeConfig?.repos?.all_read ?? false,
        lastUnderstoodAt: runtimeConfig?.last_understood_at ?? null,
        draftStale,
      }),
    [
      repos,
      runtimeConfig,
      onboarding,
      onboardingErrors,
      completeness,
      answers,
      baseline,
      approvals,
      nameFor,
      questions,
      draftStale,
    ],
  );

  // A blocked step asked for in the URL falls back to the derivation's own open step.
  const manualStage = manualOpen ? journey.stages.find((s) => s.key === manualOpen) : undefined;
  const activeKey = manualStage && manualStage.state !== "blocked" ? manualStage.key : journey.openStep;
  const activeIndex = journey.stages.findIndex((s) => s.key === activeKey);
  const activeStage = activeIndex >= 0 ? journey.stages[activeIndex] : null;

  // unit U2 (`tasks/06` Step 1): the same map the derivation itself builds — the steps and
  // the section lists never disagree about which sections are waiting on a signer.
  const openGates = useMemo(() => openSectionGates(approvals ?? []), [approvals]);

  // VD4: the steps' actions are the ones the repo row already owns — the same
  // `startGithubInstall` / `startOnboarding` / `reindexRepo` calls.
  async function handleAction(kind: string, repoId?: string) {
    // D5: re-reading the checklists fixes a failed *read*, and is not about one repo.
    if (kind === "retry_checklist") {
      loadOnboarding().catch(() => undefined);
      return;
    }
    if (!repoId) return;
    setBusy(true);
    setActionError(null);
    try {
      if (kind === "finish_installing") {
        const { install_url } = await startGithubInstall(orgId, repoId);
        window.location.assign(install_url);
        return;
      }
      if (kind === "set_up") await startOnboarding(orgId, repoId);
      if (kind === "rescan") await reindexRepo(orgId, repoId);
      loadOnboarding().catch(() => undefined);
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  // unit U2 (`tasks/06` Step 1, Review Note 2): *opens* a `section_ratification` and nothing
  // else — the section stays unsigned until the signer approves it.
  async function handleAskOne(sectionId: string, persona: string) {
    setBusy(true);
    setActionError(null);
    try {
      await openSectionRatification(sectionId, persona);
      if (productId) await reloadJourney(productId);
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  // unit U2 (`tasks/06` Step 1): every drafted section with no open gate, asked at once.
  async function handleAskAllSignoffs() {
    if (!baseline) return;
    const targets = baseline.filter((r) => r.status !== "ratified" && !openGates.has(r.id));
    setBusy(true);
    setActionError(null);
    try {
      await Promise.all(
        targets.map((r) => {
          const slot = SECTION_OWNERSHIP.find((s) => s.key === r.arc42_section);
          return slot ? openSectionRatification(r.id, slot.persona) : Promise.resolve();
        }),
      );
      if (productId) await reloadJourney(productId);
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  const partsAnswer = answers.find((a) => a.field_key === "parts");

  // unit U3 (`tasks/05` Step 4): one label change is one `parts` answer. **No job is
  // enqueued** — labels never trigger a read (ADR 0141 §1). D8: throws, so the tree shows a
  // rejected save where it was made.
  async function handleSaveParts(items: PartItem[]) {
    if (!profile) return;
    await postProfileAnswer({ product_profile_id: profile.id, field_key: "parts", value: items });
    if (productId) await reloadJourney(productId);
  }

  // unit U3 (`tasks/05` Step 5, VD8): answer, "I don't know", or dismiss — all one route.
  // Throws on failure so the card that made the call shows the error itself.
  async function handleAnswerQuestion(
    questionId: string,
    body: { option?: string; text?: string; unknown?: boolean; dismiss?: boolean },
  ): Promise<string | null> {
    if (!productId) return null;
    // ADR 0148: the resolved question may carry a `warning` (an enum answer that landed on
    // "other") — passed back so the card that asked shows it.
    const res = await answerProductQuestion(productId, questionId, body);
    await reloadJourney(productId);
    return res.warning ?? null;
  }

  // ADR 0141 §3: the click. Enqueues the cross-repo pass + derivation; admin-only on the
  // server, so a member never sees the button. Unit U4 (VD11): keeps the job id and polls it.
  async function handleRerunUnderstanding() {
    if (!productId) return;
    setBusy(true);
    setActionError(null);
    try {
      const job = await startUnderstanding(productId);
      setUnderstandingJob({ jobId: job.job_id, status: job.status });
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  // unit U5 (ADR 0146 §3, VD14/VD15): admin-only, PATCHes `product_profiles.name` only — the
  // org name is untouched. Updates `profile` in place so the heading and the parts tree root
  // both show the new name without a reload.
  async function handleRenameProduct() {
    if (!productId) return;
    const trimmed = renameValue.trim();
    if (!trimmed) return;
    setRenameBusy(true);
    setRenameError(null);
    try {
      const updated = await renameProduct(productId, trimmed);
      setProfile(updated);
      setRenameOpen(false);
    } catch (e) {
      setRenameError(e);
    } finally {
      setRenameBusy(false);
    }
  }

  const reloadNow = () => (productId ? reloadJourney(productId) : Promise.resolve());
  // A connect or remove on the Repositories view changes what the whole page derives from.
  const refreshRepos = () => {
    fetchRepoConnections(orgId)
      .then((r) => {
        setRepos(r);
        setReposLoaded(true);
        setReposError(null);
      })
      .catch(setReposError);
    reloadNow().catch(() => undefined);
  };

  // Review Note 7: the same `RerunUnderstanding` wherever it renders — one job, one poll
  // (`understandingJob` lives once, above).
  const rerunControl = (emphasis: "primary" | "secondary" = "primary") => (
    <RerunUnderstanding
      isAdmin={isAdmin}
      busy={busy}
      jobStatus={understandingJob?.status ?? null}
      onRerun={handleRerunUnderstanding}
      emphasis={emphasis}
    />
  );

  function renderStepBody(key: StageKey): JSX.Element | null {
    switch (key) {
      case "connect":
        return <YourRepos orgId={orgId} readiness={runtimeConfig?.repos ?? null} error={runtimeError} />;
      case "read":
        return (
          <>
            <CodeChangedBanner show={!!runtimeConfig?.code_changed_since_understood} />
            <ProductPartsTree
              orgId={orgId}
              productName={profile?.name ?? "Your product"}
              repos={repos}
              reposError={reposError}
              onboarding={onboarding}
              onboardingErrors={onboardingErrors}
              partsAnswer={partsAnswer}
              onSave={handleSaveParts}
              onSkipTree={() => afterTreeRef.current?.focus()}
            />
          </>
        );
      case "answer":
        return (
          <ProductQuestions
            questions={questions}
            hasAnsweredAny={hasAnsweredAny}
            repos={repos}
            readiness={runtimeConfig?.repos ?? null}
            readinessError={runtimeError}
            lastUnderstoodAt={runtimeConfig?.last_understood_at ?? null}
            error={questionsError}
            orgId={orgId}
            productId={productId}
            profileId={profile?.id ?? null}
            unresolvedCritical={unresolvedCritical}
            resolvedCritical={(allQuestions ?? []).filter(
              (q) =>
                (q.status === "answered" || q.status === "dismissed") &&
                !!q.fact_key &&
                unresolvedCritical.includes(q.fact_key),
            )}
            criticalFieldName={criticalFieldName}
            isCriticalField={isCriticalField}
            fieldFor={(key) => fieldByKey.get(key)}
            proposals={proposals}
            onAnswerField={handleAnswerField}
            onClarified={reloadNow}
            rerun={rerunControl}
            onAnswer={handleAnswerQuestion}
          />
        );
      case "review":
        return (
          <>
            {draftStale && (
              <div className={WARN}>
                <AlertTriangle className="size-4 shrink-0 text-warning" aria-hidden />
                <span className="min-w-0 flex-1">This draft is older than your latest answers or suggestions.</span>
                {rerunControl()}
              </div>
            )}
            <ArchitectureDescription
              rows={baseline}
              // D1: no product id means no baseline will ever be asked for.
              error={baselineError ?? profileError}
              openGates={openGates}
              nameFor={nameFor}
              busy={busy}
              onAsk={handleAskOne}
              productId={productId}
              openSection={openArc42Section}
              onToggleSection={setOpenArc42Section}
              notesBySection={notesBySection}
              onNotesChanged={reloadNow}
              isAdmin={isAdmin}
              currentUserId={identity.user_id}
              onOpenSignoff={() => openStep("signoff")}
            />
            {allQuestionsError ? <ErrorState error={allQuestionsError} /> : null}
          </>
        );
      case "signoff":
        // unit U5 (VD11): each drafted section's own inline decision, through the existing
        // approve/reject routes — or *Ask for sign-off* where no gate is open yet.
        return (
          <SectionSignoffList
            rows={baseline}
            error={baselineError ?? profileError}
            openGates={openGates}
            isAdmin={isAdmin}
            currentUserId={identity.user_id}
            nameFor={nameFor}
            notesBySection={notesBySection}
            busy={busy}
            rerun={rerunControl()}
            onAsk={handleAskOne}
            onReadIt={(section) => {
              setOpenArc42Section(section);
              openStep("review");
            }}
            onReloaded={reloadNow}
          />
        );
      default:
        return null;
    }
  }

  const productName = profile?.name ?? "Your product";
  const header = (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium uppercase tracking-wide text-muted">Product</span>
      {/* unit U5 (VD15, ADR 0146 §3): the product's own name — a separate fact from the
          org's, seeded once, renamed only here, admin-only. */}
      {renameOpen && isAdmin ? (
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="product-rename-input">
            Product name
          </label>
          <input
            id="product-rename-input"
            className={`${INPUT} min-w-0 flex-1 text-lg sm:max-w-md`}
            value={renameValue}
            onChange={(e) => setRenameValue(e.target.value)}
            disabled={renameBusy}
          />
          <Button size="sm" disabled={renameBusy || renameValue.trim().length === 0} onClick={handleRenameProduct}>
            Save
          </Button>
          <Button variant="ghost" size="sm" disabled={renameBusy} onClick={() => setRenameOpen(false)}>
            Cancel
          </Button>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="m-0 text-2xl font-semibold tracking-tight text-fg">{productName}</h1>
          {isAdmin && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setRenameValue(profile?.name ?? "");
                setRenameError(null);
                setRenameOpen(true);
              }}
            >
              <Pencil className="size-3.5" aria-hidden />
              Rename
            </Button>
          )}
        </div>
      )}
      {renameError ? <ErrorState error={renameError} /> : null}
    </div>
  );

  // Page-level problems, shown on every view.
  const notices = (
    <>
      {actionError ? <ErrorState error={actionError} /> : null}
      {profileError ? <ErrorState error={profileError} /> : null}
      {/* D1: the steps are derived from several reads at once, so the page says when any of
          them failed rather than quietly deriving a step from what did load. */}
      {reposError || runtimeError || approvalsError ? (
        <p className={WARN}>
          <AlertTriangle className="size-4 shrink-0 text-warning" aria-hidden />
          We couldn&apos;t load everything this page is built from, so some of it may be missing. Reload to try again.
        </p>
      ) : null}
      {/* ADR 0155 §5: a standing notice, visible whenever a critical field was dismissed or
          "I don't know"-ed, until it gets a real answer. The clarification box is in step 3. */}
      {unresolvedCritical.length > 0 ? (
        <div className={WARN}>
          <AlertTriangle className="size-4 shrink-0 text-warning" aria-hidden />
          <span className="min-w-0 flex-1">
            Some features may not work as expected: {unresolvedCritical.map(criticalFieldName).join(", ")}
          </span>
          {/* No button where it would lead nowhere: already on step 3, or no tabs yet. */}
          {!(tab === "setup" && activeKey === "answer") && !(reposLoaded && repos.length === 0) && (
            <Button variant="secondary" size="sm" onClick={() => openStep("answer")}>
              Clarify
            </Button>
          )}
        </div>
      ) : null}
    </>
  );

  // Zero repositories (a read that succeeded empty): the Connect step is the whole page,
  // the same rule as Home's setup state — no tabs of nothing.
  if (reposLoaded && repos.length === 0) {
    return (
      <div className="flex max-w-[1180px] flex-col gap-5">
        {header}
        {notices}
        <Repositories orgId={orgId} onChanged={refreshRepos} />
      </div>
    );
  }

  return (
    <div className="flex max-w-[1180px] flex-col gap-5">
      {header}
      {notices}
      {!reposLoaded && !reposError ? (
        <Loading />
      ) : (
        <Tabs value={tab} onValueChange={(v) => openTab(v as ProductTab)}>
          <TabsList aria-label="Product views">
            {TABS.map((t) => (
              <TabsTrigger key={t.key} value={t.key}>
                {t.label}
              </TabsTrigger>
            ))}
          </TabsList>

          <TabsContent value="overview">
            <Overview
              journey={journey}
              baseline={baseline}
              baselineError={baselineError ?? profileError}
              productId={productId}
              openGates={openGates}
              isAdmin={isAdmin}
              currentUserId={identity.user_id}
              nameFor={nameFor}
              notesBySection={notesBySection}
              onNotesChanged={reloadNow}
              onOpenStep={openStep}
              onOpenTab={openTab}
            />
          </TabsContent>

          <TabsContent value="setup" className="flex flex-col gap-4">
            <Stepper journey={journey} activeKey={activeKey} onOpen={openStep} stepRefs={stepRefs} />
            {activeStage && (
              <section className={CARD} aria-labelledby="open-step-title">
                <header className={CARD_HEAD}>
                  <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="text-xs font-medium text-muted">Step {activeIndex + 1}</span>
                    <h2 id="open-step-title" className={CARD_TITLE}>
                      {activeStage.label}
                    </h2>
                    <p className={LINE}>{activeStage.detail}</p>
                  </div>
                </header>
                <div className={CARD_BODY}>{renderStepBody(activeStage.key)}</div>
                {/* unit U5 (VD11): steps 3–5 render every decision inside their own bodies, so
                    the derivation's single `action` would only duplicate one of them. The
                    focus target after the parts tree sits here, on step 2's footer. */}
                {(activeStage.key === "connect" || activeStage.key === "read") && (
                  <div
                    ref={activeStage.key === "read" ? afterTreeRef : undefined}
                    id={activeStage.key === "read" ? "skip-parts-tree-target" : undefined}
                    tabIndex={activeStage.key === "read" ? -1 : undefined}
                    className={`${CARD_FOOT} empty:hidden focus-visible:outline-2 focus-visible:outline-accent`}
                  >
                    <StepAction
                      action={activeStage.action}
                      orgId={orgId}
                      isAdmin={isAdmin}
                      busy={busy}
                      onAction={handleAction}
                      onAskForSignoff={handleAskAllSignoffs}
                    />
                    {activeStage.key === "read" && (
                      <Button variant="ghost" size="sm" className="ml-auto" onClick={() => openStep("answer")}>
                        Next: {journey.stages[2]?.label}
                        <ArrowRight className="size-3.5" aria-hidden />
                      </Button>
                    )}
                  </div>
                )}
              </section>
            )}
          </TabsContent>

          <TabsContent value="repos">
            <Repositories orgId={orgId} onChanged={refreshRepos} />
          </TabsContent>

          <TabsContent value="repo-docs">
            <RepoDocsTab orgId={orgId} repos={repos} />
          </TabsContent>

          <TabsContent value="writeup">
            {repos.length > 0 ? (
              // ADR 0138: one write-up for the product, reached through any connected repo.
              <WriteUp
                orgId={orgId}
                repoId={repos[0].id}
                rows={baseline}
                error={baselineError ?? profileError}
                openGates={openGates}
                onChanged={() => {
                  reloadNow().catch(() => undefined);
                }}
              />
            ) : reposError ? (
              <ErrorState error={reposError} />
            ) : null}
          </TabsContent>

          <TabsContent value="features" className="flex flex-col gap-4">
            <BenchmarkPanel orgId={orgId} />
          </TabsContent>

          <TabsContent value="connections" className="flex flex-col gap-4">
            <StartFresh
              isAdmin={isAdmin}
              productId={productId}
              jobStatus={understandingJob?.status ?? null}
              onStarted={(job) => setUnderstandingJob({ jobId: job.job_id, status: job.status })}
            />
            <ConnectionsBetweenParts
              seams={seams}
              error={seamsError}
              isAdmin={isAdmin}
              productId={productId}
              blocks={blocks}
              onChanged={() => {
                reloadNow().catch(() => undefined);
              }}
            />
            {productId && <LogsPanel productId={productId} />}
          </TabsContent>
        </Tabs>
      )}
    </div>
  );
}
