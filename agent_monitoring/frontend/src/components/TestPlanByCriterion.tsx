import { TEST_PLAN } from "../copy";

export interface TestPlanCase {
  name?: string;
  description?: string;
  source?: string;
}

// unit U46 (ADR 0240, spec phase-b/89 VD6): the test plan's cases grouped under the signed
// spec's acceptance criteria, joined here at render. A case belongs to criterion N when its
// `source` starts "Acceptance criterion N" (N compared as a number, so 1 never claims 10) and N
// is in the list; the rest follow under "Other cases". A criterion with no case says so —
// surfaced, never enforced (ADR 0039). With no criteria the list is the flat one it always was.
const CASE_SOURCE = /^\s*acceptance criterion\s+(\d+)\b/i;

function CaseItem({ c }: { c: TestPlanCase }) {
  return (
    <li>
      <strong>{c.name}</strong>
      {c.description ? ` — ${c.description}` : ""}
      {c.source ? (
        <span className="text-muted">
          {" "}
          ({TEST_PLAN.caseSourceLabel}: {c.source})
        </span>
      ) : null}
    </li>
  );
}

export default function TestPlanByCriterion({
  criteria,
  cases,
}: {
  criteria: string[];
  cases: TestPlanCase[];
}) {
  if (criteria.length === 0) {
    return (
      <ul className="m-0 mt-1 list-disc pl-5 text-sm">
        {cases.map((c, i) => (
          <CaseItem key={i} c={c} />
        ))}
      </ul>
    );
  }
  const byCriterion: TestPlanCase[][] = criteria.map(() => []);
  const other: TestPlanCase[] = [];
  for (const c of cases) {
    const n = Number(CASE_SOURCE.exec(c.source ?? "")?.[1]);
    if (Number.isInteger(n) && n >= 1 && n <= criteria.length) byCriterion[n - 1].push(c);
    else other.push(c);
  }
  return (
    <div className="mt-1 flex flex-col gap-2 text-sm">
      {criteria.map((text, i) => (
        <div key={i}>
          <strong>
            {TEST_PLAN.criterionLabel(i + 1)}: {text}
          </strong>
          {byCriterion[i].length === 0 ? (
            <p className="m-0 text-muted">{TEST_PLAN.noCaseYet}</p>
          ) : (
            <ul className="m-0 list-disc pl-5">
              {byCriterion[i].map((c, j) => (
                <CaseItem key={j} c={c} />
              ))}
            </ul>
          )}
        </div>
      ))}
      {other.length > 0 && (
        <div>
          <strong>{TEST_PLAN.otherCases}</strong>
          <ul className="m-0 list-disc pl-5">
            {other.map((c, i) => (
              <CaseItem key={i} c={c} />
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
