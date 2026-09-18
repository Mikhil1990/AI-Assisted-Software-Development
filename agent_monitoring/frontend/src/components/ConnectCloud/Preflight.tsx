// The pre-flight readiness question and the "what stops you" disclosure (unit R14).
import type { CloudGrantPreflight } from "../../types";
import { CLOUD_PREFLIGHT_CANNOT_VERIFY_COPY, CLOUD_PREFLIGHT_QUESTION, CLOUD_WHAT_STOPS_YOU_COPY } from "./copy";
import { Choice, Disclosure, NOTE } from "./ui";

// playbook §5: one click away, never buried — the honest answer is stronger than reassurance.
export function WhatStopsYou({ cloud }: { cloud: string }) {
  return (
    <Disclosure summary="What stops you reading everything?">
      <p className={NOTE}>{CLOUD_WHAT_STOPS_YOU_COPY[cloud]}</p>
    </Disclosure>
  );
}

export const PREFLIGHT_LABELS: Record<CloudGrantPreflight, string> = {
  yes: "Yes, I can",
  no: "No — someone else holds that access",
  unknown: "I don't know",
};

// ADR 0082 §2, Step 2. *I don't know* is a first-class answer, not a dead end — it routes to
// delegation. We cannot verify any of this and the copy says so (VD3).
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
    <fieldset className="m-0 flex min-w-0 flex-col gap-1.5 border-0 p-0">
      <legend className="mb-1 p-0 text-sm font-semibold text-fg">{CLOUD_PREFLIGHT_QUESTION[cloud]}</legend>
      {(["yes", "no", "unknown"] as CloudGrantPreflight[]).map((v) => (
        <Choice key={v}>
          <input
            type="radio"
            name={`preflight-${cloud}`}
            checked={value === v}
            disabled={disabled}
            onChange={() => onChange(v)}
          />
          <span>{PREFLIGHT_LABELS[v]}</span>
        </Choice>
      ))}
      <p className={NOTE}>{CLOUD_PREFLIGHT_CANNOT_VERIFY_COPY}</p>
    </fieldset>
  );
}
