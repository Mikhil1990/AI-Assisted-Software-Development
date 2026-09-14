// The org product profile panel (unit D6, ADR 0077).
//
// Split out of the former single-file pages/Settings.tsx.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ensureOrgProductProfile,
  fetchOntology,
  fetchProductProfile,
  fetchProfileCompleteness,
} from "../../api";
import type {
  Ontology,
  OntologyCategory,
  ProfileAnswer,
  ProfileCompleteness,
} from "../../types";

// Unit D6 (phase-d/13 tasks/03, ADR 0071 §7 / ADR 0077): the onboarding-interview
// product profile for this org — one category checklist with per-category progress,
// what is still missing (by plain-language label, never field_key), and whether a
// category awaits a signature. Progress comes straight from
// GET …/profile/completeness (VD7) — never computed here. Ratification happens in the
// approval inbox; this panel only links to it (N10).
export function ProductProfilePanel({ orgId }: { orgId: string }) {
  const [ontology, setOntology] = useState<Ontology | null>(null);
  const [completeness, setCompleteness] = useState<ProfileCompleteness | null>(null);
  const [answers, setAnswers] = useState<ProfileAnswer[]>([]);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await ensureOrgProductProfile(orgId);
        // unit U1 (ADR 0129 VD10): read the question list at the profile's own stored
        // `ontology_version` — the same version completeness is scored against. Fetching
        // the route's default version instead scores one category's answers against a
        // question list that isn't the one they were answered from.
        const [ont, comp, prof] = await Promise.all([
          fetchOntology(orgId, profile.ontology_version),
          fetchProfileCompleteness(orgId, profile.id),
          fetchProductProfile(orgId, profile.id),
        ]);
        if (cancelled) return;
        setOntology(ont);
        setCompleteness(comp);
        setAnswers(prof.answers ?? []);
      } catch (e) {
        if (!cancelled) setError(e);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [orgId]);

  if (error) return null;
  if (!ontology || !completeness) return null;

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
      : { label: "awaiting your signature", cls: "badge badge-failed" };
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

  return (
    <div className="baseline-panel">
      <p className="hint" style={{ margin: "10px 0 4px" }}>
        Product profile — questions about your product
      </p>
      {/* VD8: no answer/confirm control on this screen (that's U2) — say so plainly. */}
      <p className="hint" style={{ margin: "0 0 4px" }}>
        Answers are filled in when setup runs. Answering from this screen isn't built yet.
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
            <ul className="onboarding-checklist">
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
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </div>
  );
}
