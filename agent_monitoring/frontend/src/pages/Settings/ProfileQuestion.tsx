// One profile question, answerable in place (unit U2, ADR 0134 §3, spec phase-b/40 VD5).
//
// What this is not: nothing here approves anything. *Confirm* on a suggested answer posts
// that same value as a person's answer — it does not resolve the category's
// `profile_ratification`, which stays a decision made in the Inbox by whoever signs it
// (Review Note 2, ADR 0035). Nothing on this page resolves an approval.
import { useState } from "react";
import { ApiError, postProfileAnswer } from "../../api";
import { optionLabel } from "../../copy";
import type { OntologyField, ProfileAnswer } from "../../types";

// `agent_core/ontology/loader.py::UNKNOWN_ANSWER` — the stored sentinel for "I don't know".
const UNKNOWN_ANSWER = "__unknown__";

export function parseAnswerValue(answer: ProfileAnswer | undefined): unknown {
  if (!answer || answer.value_json == null) return undefined;
  try {
    return JSON.parse(answer.value_json);
  } catch {
    return answer.value_json;
  }
}

/** What a stored answer reads as in a sentence — never a raw JSON blob. */
export function describeValue(value: unknown): string {
  if (value === UNKNOWN_ANSWER) return "I don't know";
  if (value == null || value === "") return "—";
  if (Array.isArray(value)) {
    return value
      .map((v) => (v && typeof v === "object" ? Object.values(v as Record<string, unknown>).filter(Boolean).join(" · ") : String(v)))
      .join(", ");
  }
  if (typeof value === "object") return Object.values(value as Record<string, unknown>).join(" · ");
  return String(value);
}

type RecordItem = Record<string, string>;

function emptyItem(field: OntologyField): RecordItem {
  const item: RecordItem = {};
  for (const f of field.item_fields ?? []) item[f.key] = "";
  return item;
}

/** The draft state one input holds, per field type. */
function initialDraft(field: OntologyField, value: unknown): { text: string; items: RecordItem[] } {
  if (field.type === "record_list") {
    const items = Array.isArray(value)
      ? value.map((v) => ({ ...emptyItem(field), ...(v && typeof v === "object" ? (v as RecordItem) : {}) }))
      : [emptyItem(field)];
    return { text: "", items: items.length > 0 ? items : [emptyItem(field)] };
  }
  if (field.type === "list") {
    return { text: Array.isArray(value) ? value.join("\n") : "", items: [] };
  }
  if (value === UNKNOWN_ANSWER || value == null) return { text: "", items: [] };
  return { text: String(value), items: [] };
}

function draftToValue(field: OntologyField, draft: { text: string; items: RecordItem[] }): unknown {
  if (field.type === "record_list") {
    return draft.items
      .filter((item) => Object.values(item).some((v) => v.trim() !== ""))
      .map((item) => {
        const out: RecordItem = {};
        for (const f of field.item_fields ?? []) out[f.key] = (item[f.key] ?? "").trim();
        return out;
      });
  }
  if (field.type === "list") {
    return draft.text.split("\n").map((line) => line.trim()).filter(Boolean);
  }
  return draft.text.trim();
}

export function ProfileQuestion({
  field,
  answer,
  productProfileId,
  isAdmin,
  onSaved,
}: {
  field: OntologyField;
  answer: ProfileAnswer | undefined;
  productProfileId: string;
  isAdmin: boolean;
  onSaved: () => Promise<unknown> | void;
}) {
  const stored = parseAnswerValue(answer);
  const isAuto = answer?.produced_by === "auto";
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(() => initialDraft(field, stored));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  // VD6: a question whose answer writes through into workspace configuration is the
  // admin's to answer, and the server already refuses anyone else (`tasks/03`). The
  // member sees the value and why it is not theirs to change — never a disabled control
  // with no explanation.
  const adminOnly = field.writes_through_to === "org_runtime_config";
  const readOnly = adminOnly && !isAdmin;

  async function save(value: unknown, unknown?: boolean) {
    setBusy(true);
    setMessage(null);
    try {
      await postProfileAnswer({
        product_profile_id: productProfileId,
        field_key: field.key,
        ...(unknown ? { unknown: true } : { value }),
      });
      setEditing(false);
      await onSaved();
    } catch (e) {
      // A 403 is the VD6 rule, not a fault — it reads as the same plain sentence the
      // member already sees, never as a raw error (`tasks/05` Step 4).
      if (e instanceof ApiError && e.status === 403) {
        setMessage("An admin answers this one.");
      } else {
        setMessage(e instanceof ApiError ? e.message : "That didn't save. Try again.");
      }
    } finally {
      setBusy(false);
    }
  }

  function renderInput() {
    if (field.type === "record_list") {
      return (
        <div className="profile-record-list">
          {draft.items.map((item, idx) => (
            <div key={idx} className="profile-record-row">
              {(field.item_fields ?? []).map((itemField) => (
                <label key={itemField.key} className="profile-record-cell">
                  <span className="hint" style={{ margin: 0 }}>{itemField.label}</span>
                  {itemField.enum_values ? (
                    <select
                      className="input"
                      value={item[itemField.key] ?? ""}
                      onChange={(e) => {
                        const items = [...draft.items];
                        items[idx] = { ...items[idx], [itemField.key]: e.target.value };
                        setDraft({ ...draft, items });
                      }}
                    >
                      <option value="">Choose…</option>
                      {itemField.enum_values.map((v) => (
                        <option key={v} value={v}>{v}</option>
                      ))}
                    </select>
                  ) : (
                    <input
                      className="input"
                      type="text"
                      value={item[itemField.key] ?? ""}
                      onChange={(e) => {
                        const items = [...draft.items];
                        items[idx] = { ...items[idx], [itemField.key]: e.target.value };
                        setDraft({ ...draft, items });
                      }}
                    />
                  )}
                </label>
              ))}
              {draft.items.length > 1 && (
                <button
                  className="btn btn-sm btn-ghost"
                  onClick={() => setDraft({ ...draft, items: draft.items.filter((_, i) => i !== idx) })}
                >
                  Remove
                </button>
              )}
            </div>
          ))}
          <button
            className="btn btn-sm"
            onClick={() => setDraft({ ...draft, items: [...draft.items, emptyItem(field)] })}
          >
            Add another
          </button>
        </div>
      );
    }
    if (field.type === "list") {
      return (
        <textarea
          className="input"
          rows={3}
          placeholder="One per line"
          value={draft.text}
          onChange={(e) => setDraft({ ...draft, text: e.target.value })}
        />
      );
    }
    if (field.enum_values && field.enum_values.length > 0) {
      return (
        <select className="input" value={draft.text} onChange={(e) => setDraft({ ...draft, text: e.target.value })}>
          <option value="">Choose…</option>
          {field.enum_values.map((v) => (
            <option key={v} value={v}>{optionLabel(field.key, v)}</option>
          ))}
        </select>
      );
    }
    return (
      <input
        className="input"
        type="text"
        value={draft.text}
        onChange={(e) => setDraft({ ...draft, text: e.target.value })}
      />
    );
  }

  const answered = answer != null && !isAuto && stored !== undefined;
  const shown = (v: unknown) => (typeof v === "string" ? describeValue(optionLabel(field.key, v)) : describeValue(v));

  return (
    <li className="profile-question">
      <div className="profile-question-head">
        <span className="profile-question-label">
          {field.label}
          {field.required && <span className="hint" style={{ margin: "0 0 0 4px" }}>required</span>}
        </span>
        {answered && <span className="hint" style={{ margin: 0 }}>{shown(stored)}</span>}
      </div>
      <p className="hint" style={{ margin: "0 0 4px" }}>{field.question}</p>

      {readOnly ? (
        <p className="hint" style={{ margin: 0 }}>
          {stored !== undefined && <>{shown(stored)} · </>}An admin answers this one.
        </p>
      ) : isAuto && !editing ? (
        // VD5: a detected guess is shown as a proposal, not an answer. Confirming it
        // posts the *same value* as this person's own answer — it approves nothing.
        <div className="settings-row">
          <span>Suggested: <em>{shown(stored)}</em></span>
          <button className="btn btn-sm btn-primary" disabled={busy} onClick={() => save(stored)}>
            {busy ? "Saving…" : "Confirm"}
          </button>
          <button className="link-button" disabled={busy} onClick={() => setEditing(true)}>
            Change
          </button>
        </div>
      ) : editing || !answered ? (
        <div className="profile-question-form">
          {renderInput()}
          <div className="settings-row" style={{ marginTop: 4 }}>
            <button
              className="btn btn-sm btn-primary"
              disabled={busy}
              onClick={() => save(draftToValue(field, draft))}
            >
              {busy ? "Saving…" : "Save"}
            </button>
            {/* "I don't know" is a way out, not a peer of Save — a text link, not a button. */}
            <button className="link-button" disabled={busy} onClick={() => save(null, true)}>
              I don't know
            </button>
            {editing && (
              <button className="link-button" disabled={busy} onClick={() => setEditing(false)}>
                Cancel
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="settings-row">
          <button
            className="link-button"
            onClick={() => {
              setDraft(initialDraft(field, stored));
              setEditing(true);
            }}
          >
            Change
          </button>
        </div>
      )}
      {message && <p className="hint" style={{ margin: "2px 0 0" }}>{message}</p>}
    </li>
  );
}
