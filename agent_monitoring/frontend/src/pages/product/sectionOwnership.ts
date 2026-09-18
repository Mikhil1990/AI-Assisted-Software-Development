// The accountable persona per arc42 section (spec-ontology.md § Section ownership).
// Hard-coded here per unit D5 `tasks/02` — stable reference data, not something to
// fetch. This is the *ownership* table, distinct from `Dossier.tsx`'s SECTIONS (the
// five dossier-amendment gates, a narrower and differently-scoped mapping). Exported so
// unit U2 (`tasks/06`) can ask for a sign-off from Product without a second copy of it —
// it must match `agent_monitoring/api/_helpers.py::SECTION_ACCOUNTABLE_PERSONA`, which
// validates `persona` server-side.
export const SECTION_OWNERSHIP: { key: string; label: string; persona: string; personaLabel: string }[] = [
  { key: "01", label: "Introduction & Goals", persona: "product_manager", personaLabel: "Product Manager" },
  { key: "02", label: "Constraints", persona: "architect", personaLabel: "Architect" },
  { key: "03", label: "Context & Scope", persona: "product_manager", personaLabel: "Product Manager" },
  { key: "04", label: "Solution Strategy", persona: "architect", personaLabel: "Architect" },
  { key: "05", label: "Building Block View", persona: "architect", personaLabel: "Architect" },
  { key: "06", label: "Runtime View", persona: "architect", personaLabel: "Architect" },
  { key: "07", label: "Deployment View", persona: "sre_ops", personaLabel: "SRE / Ops" },
  { key: "08", label: "Cross-cutting Concepts", persona: "architect", personaLabel: "Architect" },
  { key: "09", label: "Architecture Decisions", persona: "architect", personaLabel: "Architect" },
  { key: "10", label: "Quality Requirements", persona: "qa_test_owner", personaLabel: "QA / Test Owner" },
  { key: "11", label: "Risks & Technical Debt", persona: "tech_lead", personaLabel: "Tech Lead" },
  { key: "12", label: "Glossary", persona: "domain_expert", personaLabel: "Domain Expert" },
];
