// Known log noise and the log profile (unit U8, ADR 0174 §4/§5/§9), on Product's Connections
// tab. Marking is a technical-slot / admin call the server enforces; a drafted profile is only
// a draft until a person confirms it, and dismiss stores nothing.
import { useEffect, useState } from "react";
import { confirmLogProfile, draftLogProfile, fetchLogProfile, fetchLogSignals, markLogSignal } from "../../api";
import type { LogProfile, LogSignal } from "../../api";
import { Button } from "@/components/ui/button";
import { INPUT } from "../../components/card-parts";
import { CARD, CARD_BODY, CARD_HEAD, CARD_TITLE, LINE } from "./ui";

export function LogsPanel({ productId }: { productId: string }) {
  const [signals, setSignals] = useState<LogSignal[]>([]);
  const [echo, setEcho] = useState<Record<string, boolean>>({});
  const [profile, setProfile] = useState<LogProfile | null>(null);
  const [draft, setDraft] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const reload = () => fetchLogSignals(productId).then(setSignals).catch(() => undefined);
  useEffect(() => {
    reload();
    fetchLogProfile(productId).then((r) => setProfile(r.profile)).catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [productId]);

  async function mark(id: string, state: "known" | "fixed") {
    setMessage("");
    try {
      await markLogSignal(productId, id, { state, echo_to_section_11: state === "known" && !!echo[id] });
      await reload();
    } catch (e) {
      setMessage(String(e));
    }
  }

  async function makeDraft() {
    setBusy(true);
    setMessage("");
    try {
      setDraft(JSON.stringify((await draftLogProfile(productId)).draft, null, 2));
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    setBusy(true);
    setMessage("");
    try {
      const saved = await confirmLogProfile(productId, JSON.parse(draft ?? "{}"));
      setProfile(saved.profile);
      setDraft(null);
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (signals.length === 0 && !profile && draft === null) {
    return (
      <section className={CARD} aria-labelledby="logs-title">
        <header className={CARD_HEAD}>
          <h2 id="logs-title" className={CARD_TITLE}>Log errors</h2>
        </header>
        <div className={CARD_BODY}>
          <p className={LINE}>No log errors remembered yet. Run the log digest to start.</p>
          <div><Button size="sm" variant="secondary" disabled={busy} onClick={makeDraft}>Draft log profile</Button></div>
          {message ? <p role="alert" className="m-0 text-sm text-danger">{message}</p> : null}
        </div>
      </section>
    );
  }
  return (
    <section className={CARD} aria-labelledby="logs-title">
      <header className={CARD_HEAD}>
        <h2 id="logs-title" className={CARD_TITLE}>Log errors</h2>
      </header>
      <div className={CARD_BODY}>
        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {signals.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center gap-2 text-sm text-fg">
              <span className="min-w-0 flex-1 break-words">{s.masked_template}</span>
              <span className="text-muted">
                {s.state === "known" ? `Known (marked by ${s.marked_by ?? "someone"})` : s.state === "fixed" ? "Fixed" : "Seen"}
              </span>
              {s.state !== "known" && (
                <>
                  <label className="text-xs text-muted">
                    <input type="checkbox" checked={!!echo[s.id]} onChange={(e) => setEcho({ ...echo, [s.id]: e.target.checked })} />{" "}
                    also record as a risk in §11
                  </label>
                  <Button size="sm" variant="secondary" onClick={() => mark(s.id, "known")}>Mark known</Button>
                </>
              )}
              {s.state === "known" && <Button size="sm" variant="secondary" onClick={() => mark(s.id, "fixed")}>Mark fixed</Button>}
            </li>
          ))}
        </ul>
        <h3 className="m-0 text-sm font-semibold text-fg">Log profile</h3>
        {draft !== null ? (
          <>
            <p className={LINE}>A draft — nothing takes effect until you confirm it.</p>
            <textarea className={`${INPUT} w-full font-mono`} rows={10} value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Draft log profile" />
            <div className="flex gap-2">
              <Button size="sm" disabled={busy} onClick={confirm}>Confirm profile</Button>
              <Button size="sm" variant="secondary" onClick={() => setDraft(null)}>Dismiss</Button>
            </div>
          </>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <p className={LINE}>{profile ? `${profile.watch_terms.length} watch term(s) confirmed.` : "No profile yet."}</p>
            <Button size="sm" variant="secondary" disabled={busy} onClick={makeDraft}>Draft log profile</Button>
          </div>
        )}
        {message ? <p role="alert" className="m-0 text-sm text-danger">{message}</p> : null}
      </div>
    </section>
  );
}
