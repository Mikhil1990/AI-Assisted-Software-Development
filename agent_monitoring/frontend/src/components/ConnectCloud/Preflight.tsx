// The pre-flight readiness question and the "what stops you" disclosure (unit R14).
//
// Split out of the former single-file components/ConnectCloud.tsx.

import type {
  CloudGrantPreflight,
} from "../../types";
import { CLOUD_PREFLIGHT_CANNOT_VERIFY_COPY, CLOUD_PREFLIGHT_QUESTION, CLOUD_WHAT_STOPS_YOU_COPY } from "./copy";

// playbook §5 one click away, never buried (Step 3). A `<details>` so the honest answer
// — which is stronger than reassurance — is there for the security reviewer without
// pushing it at the founder.
export function WhatStopsYou({ cloud }: { cloud: string }) {
  return (
    <details className="cloud-what-stops-you">
      <summary>What stops you reading everything?</summary>
      <p className="hint" style={{ marginTop: 8 }}>{CLOUD_WHAT_STOPS_YOU_COPY[cloud]}</p>
    </details>
  );
}

export const PREFLIGHT_LABELS: Record<CloudGrantPreflight, string> = {
  yes: "Yes, I can",
  no: "No — someone else holds that access",
  unknown: "I don't know",
};

// The pre-flight readiness declaration (ADR 0082 §2, Step 2). *I don't know* is a
// first-class answer, not a dead end — it routes to delegation (`tasks/02`), it does not
// block. We cannot verify any of this and the copy says so (VD3).
export function PreflightQuestion({
  cloud,
  value,
  onChange,
  disabled,
}: {
  cloud: string;
  value: CloudGrantPreflight | null;
  onChange: (v: CloudGrantPreflight) => void;
  disabled?: boolean;
}) {
  return (
    <div className="cloud-preflight">
      <p style={{ margin: "0 0 6px", fontWeight: 600 }}>{CLOUD_PREFLIGHT_QUESTION[cloud]}</p>
      {(["yes", "no", "unknown"] as CloudGrantPreflight[]).map((v) => (
        <label key={v} className="cloud-scope">
          <input
            type="radio"
            name={`preflight-${cloud}`}
            checked={value === v}
            disabled={disabled}
            onChange={() => onChange(v)}
          />
          <span>{PREFLIGHT_LABELS[v]}</span>
        </label>
      ))}
      <p className="hint" style={{ marginTop: 6 }}>{CLOUD_PREFLIGHT_CANNOT_VERIFY_COPY}</p>
    </div>
  );
}

