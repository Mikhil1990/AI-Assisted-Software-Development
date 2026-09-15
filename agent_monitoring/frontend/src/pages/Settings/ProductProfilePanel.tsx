// The org product profile panel (unit D6, ADR 0077).
//
// Split out of the former single-file pages/Settings.tsx.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { fetchOntology } from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import type {
  Ontology,
  OntologyCategory,
  OntologyField,
  ProductProfile,
  ProfileAnswer,
  ProfileCompleteness,
} from "../../types";
import { ProfileQuestion } from "./ProfileQuestion";

// Unit D6 (phase-d/13 tasks/03, ADR 0071 §7 / ADR 0077): the onboarding-interview
// product profile for this org — one category checklist with per-category progress,
// what is still missing (by plain-language label, never field_key), and whether a
// category awaits a signature. Progress comes straight from
// GET …/profile/completeness (VD7) — never computed here. Ratification happens in the
// approval inbox; this panel only links to it (N10).
//
// unit U2 (`tasks/04` Step 2): the profile, its completeness and its answers are read
// once by Product.tsx and passed in — the stage strip derives from the same values, so
// the strip and this panel can never disagree about how much is answered. The question
// list stays a read of this panel's own, keyed to the profile's stored version.
export function ProductProfilePanel({
  orgId,
  profile,
  completeness,
  answers,
  isAdmin,
  onAnswered,
}: {
  orgId: string;
  profile: ProductProfile | null;
  completeness: ProfileCompleteness | null;
  answers: ProfileAnswer[];
  isAdmin: boolean;
  onAnswered: () => Promise<unknown> | void;
}) {
  const [ontology, setOntology] = useState<Ontology | null>(null);
  const [error, setError] = useState<unknown>(null);
  // Which categories the person has opened. Held here, not derived from progress, so a
  // save (which re-renders with new completeness) never snaps a category shut or open
  // under them. Every category starts closed; its summary says how much work is inside.
  const [openCats, setOpenCats] = useState<Set<string>>(() => new Set());

  useEffect(() => {
    if (!profile) return;
    let cancelled = false;
    // unit U1 (ADR 0129 VD10): read the question list at the profile's own stored
    // `ontology_version` — the same version completeness is scored against. Fetching
    // the route's default version instead scores one category's answers against a
    // question list that isn't the one they were answered from.
    fetchOntology(orgId, profile.ontology_version)
      .then((ont) => {
        if (!cancelled) setOntology(ont);
      })
      .catch((e) => {
        if (!cancelled) setError(e);
      });
    return () => {
      cancelled = true;
    };
  }, [orgId, profile]);

  if (error || !ontology || !completeness) {
    return (
      <section className="card">
        <h2>Product profile</h2>
        {error ? <ErrorState error={error} /> : <Loading />}
      </section>
    );
  }

  const answerByKey = new Map(answers.map((a) => [a.field_key, a]));
  const overallPct = Math.round(completeness.overall * 100);

  function categoryState(cat: OntologyCategory): { label: string; cls: string } {
    const required = cat.fields.filter((f) => f.required);
    if (required.length === 0) return { label: "no required fields", cls: "badge" };
    const stats = completeness!.by_category[cat.key];
    const answered = stats?.answered ?? 0;
    if (answered === 0) return { label: "not started", cls: "badge badge-queued" };
    if (answered < (stats?.total ?? required.length)) return { label: "in progress", cls: "badge badge-queued" };
    const allRatified = required.every((f) => answerByKey.get(f.key)?.status === "ratified");
    return allRatified
      ? { label: "signed off", cls: "badge badge-succeeded" }
      : { label: "awaiting your signature", cls: "badge badge-pending_approval" };
  }

  const missingLabels = (catKey: string) => {
    const cat = ontology.categories.find((c) => c.key === catKey);
    if (!cat) return [];
    return completeness.missing_required
      .map((k) => cat.fields.find((f) => f.key === k)?.label)
      .filter((x): x is string => Boolean(x));
  };

  // Presentation only (unit R14 follow-up, frontend-ux): the flat 12-row list is grouped
  // by how far each category has got. Every row keeps its own badge, its `answered/total`
  // count, its approval-inbox link and its verbatim "still needed: …" line — the grouping
  // adds headings and an order, and removes nothing. Categories with no required fields
  // are their own trailing group rather than being filed under "not started", which they
  // are not.
  const GROUPS: { key: string; heading: string; states: string[] }[] = [
    { key: "answered", heading: "Answered", states: ["signed off", "awaiting your signature"] },
    { key: "started", heading: "Started", states: ["in progress"] },
    { key: "not_started", heading: "Not started", states: ["not started"] },
    { key: "none", heading: "No required questions", states: ["no required fields"] },
  ];

  const rows = ontology.categories.map((cat) => ({ cat, st: categoryState(cat) }));

  // `tasks/05` Step 2 — the order questions are asked in: what is required and missing
  // first, then the guesses waiting to be confirmed, then everything optional.
  function questionOrder(cat: OntologyCategory): OntologyField[] {
    const rank = (f: OntologyField): number => {
      const answer = answerByKey.get(f.key);
      const isAuto = answer?.produced_by === "auto";
      if (f.required && (!answer || isAuto)) return 0;
      if (isAuto) return 1;
      return 2;
    };
    return [...cat.fields].sort((a, b) => rank(a) - rank(b));
  }

  // What a category's closed summary says is inside: unanswered questions and detected
  // guesses waiting for a person, zeros left out.
  function workload(cat: OntologyCategory): string {
    let unanswered = 0;
    let toConfirm = 0;
    for (const f of cat.fields) {
      const a = answerByKey.get(f.key);
      if (!a) unanswered += 1;
      else if (a.produced_by === "auto") toConfirm += 1;
    }
    const parts = [`${cat.fields.length} question${cat.fields.length === 1 ? "" : "s"}`];
    if (unanswered > 0) parts.push(`${unanswered} unanswered`);
    if (toConfirm > 0) parts.push(`${toConfirm} to confirm`);
    return parts.join(" · ");
  }

  return (
    <section className="card">
      <h2>Product profile</h2>
      {/* phase-b/39 VD8's disclaimer about answering from this screen is gone — unit U2
          `tasks/05` built the form below, so that sentence would now be untrue. */}
      <p className="hint" style={{ margin: "0 0 4px" }}>
        Setup fills in what it can detect. Anything it guessed is a suggestion until a
        person confirms it.
      </p>
      <p className="hint" style={{ margin: "0 0 4px" }}>
        {overallPct}% of required questions answered
      </p>
      {GROUPS.map((group) => {
        const inGroup = rows.filter((r) => group.states.includes(r.st.label));
        if (inGroup.length === 0) return null;
        return (
          <div key={group.key} className="profile-group">
            <p className="profile-group-heading">
              {group.heading}{" "}
              <span className="hint" style={{ margin: 0, fontWeight: 400 }}>
                ({inGroup.length})
              </span>
            </p>
            <ul className="onboarding-checklist profile-category-list">
              {inGroup.map(({ cat, st }) => {
                const stats = completeness.by_category[cat.key];
                const missing = missingLabels(cat.key);
                return (
                  <li key={cat.key}>
                    {cat.label}{" "}
                    <span className="hint" style={{ margin: 0 }}>
                      {stats ? `${stats.answered}/${stats.total}` : "0/0"}
                    </span>{" "}
                    <span className={st.cls}>
                      <span className="badge-dot" />
                      {st.label}
                    </span>
                    {st.label === "awaiting your signature" && (
                      <Link
                        to={`/orgs/${orgId}/approvals`}
                        style={{ margin: "0 0 0 6px", fontSize: 12 }}
                      >
                        open the approval inbox
                      </Link>
                    )}
                    {missing.length > 0 && (
                      <div className="hint" style={{ margin: "2px 0 0 20px" }}>
                        still needed: {missing.join(", ")}
                      </div>
                    )}
                    {/* VD5: the questions themselves, answerable here. Behind a
                        disclosure so the twelve-category overview stays readable —
                        the strip's *Review profile answers* scrolls to this panel. */}
                    {profile && (
                      <details
                        className="profile-questions"
                        open={openCats.has(cat.key)}
                        onToggle={(e) => {
                          const isOpen = e.currentTarget.open;
                          setOpenCats((prev) => {
                            if (prev.has(cat.key) === isOpen) return prev;
                            const next = new Set(prev);
                            if (isOpen) next.add(cat.key);
                            else next.delete(cat.key);
                            return next;
                          });
                        }}
                      >
                        <summary className="hint">{workload(cat)}</summary>
                        <ul className="profile-question-list">
                          {questionOrder(cat).map((f) => (
                            <ProfileQuestion
                              key={f.key}
                              field={f}
                              answer={answerByKey.get(f.key)}
                              productProfileId={profile.id}
                              isAdmin={isAdmin}
                              onSaved={onAnswered}
                            />
                          ))}
                        </ul>
                      </details>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </section>
  );
}
