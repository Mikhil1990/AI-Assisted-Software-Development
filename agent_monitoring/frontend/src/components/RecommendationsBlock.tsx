import { useEffect, useState } from "react";
import { addRecommendation, fetchRecommendations } from "../api";
import { memberName } from "../members";
import { formatDateTime } from "../format";
import type { Approval, OrgMember, Recommendation } from "../types";

// unit S4 (ADR 0037 / ADR 0062), lifted to a shared component by unit S7 tasks/02
// (ADR 0113 §6): recommendations are advice on a pending decision — from anyone in the
// org, never a signature. Rendered as a distinct block (not a sign-off line), and the
// gate stays `pending` no matter how many are attached: the resolution path never reads
// them. Renders on every Inbox card, not only Dossier gates.
//
// `recommendations` is optional: the Dossier page already holds every gate's list in its
// dossier-detail map and passes it, adding no request; the Inbox has no such map, so
// omitting the prop makes this component fetch its own via the existing GET route.
export default function RecommendationsBlock({
  approval,
  recommendations,
  membersById,
  onAction,
}: {
  approval: Approval;
  recommendations?: Recommendation[];
  membersById: Map<string, OrgMember>;
  onAction: () => void;
}) {
  const [ownList, setOwnList] = useState<Recommendation[] | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canRecommend = approval.status === "pending";
  const selfManaged = recommendations === undefined;

  useEffect(() => {
    if (!selfManaged) return;
    let cancelled = false;
    fetchRecommendations(approval.id)
      .then((list) => {
        if (!cancelled) setOwnList(list);
      })
      .catch((e) => {
        if (!cancelled) setError(String(e));
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [approval.id, selfManaged]);

  const list = recommendations ?? ownList ?? [];

  async function handleAdd() {
    if (!draft.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await addRecommendation(approval.id, draft.trim());
      setDraft("");
      if (selfManaged) setOwnList(await fetchRecommendations(approval.id));
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="dossier-recommendations">
      {list.map((r) => (
        <div key={r.id} className="settings-row">
          <span className="hint">💬 Recommendation</span>
          <span className="hint">
            {memberName(membersById.get(r.author_user_id), r.author_email || r.author_user_id)} ·{" "}
            {formatDateTime(r.created_at)}
          </span>
          <span className="recommendation-body">{r.body}</span>
        </div>
      ))}
      {list.length === 0 && <div className="hint">No recommendations yet.</div>}
      {canRecommend && (
        <div className="settings-row">
          <input
            className="input"
            type="text"
            placeholder="Add a recommendation (advice, not a sign-off)"
            value={draft}
            disabled={busy}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button className="btn" disabled={busy || !draft.trim()} onClick={handleAdd}>
            Add recommendation
          </button>
        </div>
      )}
      {error && <div className="error-banner">{error}</div>}
    </div>
  );
}
