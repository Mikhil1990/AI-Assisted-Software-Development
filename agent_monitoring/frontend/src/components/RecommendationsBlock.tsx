import { useEffect, useState } from "react";
import { MessageSquare } from "lucide-react";
import { addRecommendation, fetchRecommendations, promoteRecommendation } from "../api";
import { memberName } from "../members";
import { formatDateTime } from "../format";
import type { Approval, OrgMember, Recommendation } from "../types";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";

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
  promote,
}: {
  approval: Approval;
  recommendations?: Recommendation[];
  membersById: Map<string, OrgMember>;
  onAction: () => void;
  // spec phase-b/60 (ADR 0189 §2): only passed on the request page, and only for the attached
  // gate's owning persona / an org admin — everyone else gets no verb (the route enforces it too).
  promote?: { dossierId: string; promotedIds: Set<string> };
}) {
  const [ownList, setOwnList] = useState<Recommendation[] | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // ADR 0162: collapsed to one quiet control. An empty always-open box ("No
  // recommendations yet" + an input) sat on every card between the content and the verbs.
  const [open, setOpen] = useState(false);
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

  async function handlePromote(recommendationId: string, dossierId: string) {
    setBusy(true);
    setError(null);
    try {
      await promoteRecommendation(dossierId, recommendationId);
      onAction(); // the page re-reads; no optimistic insert
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (list.length === 0 && !canRecommend) return null;

  return (
    <div className="recommendations flex flex-col gap-2">
      <Tooltip content="Advice for whoever decides. It is not a sign-off.">
        <Button
          variant="ghost"
          size="sm"
          className="self-start"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
        >
          <MessageSquare className="size-3.5" aria-hidden />
          {list.length === 0 ? "Comment" : `${list.length} ${list.length === 1 ? "comment" : "comments"}`}
        </Button>
      </Tooltip>
      {open && (
        <div className="flex flex-col gap-3 rounded-md border border-border bg-surface-sunken p-3">
          {list.map((r) => {
            const author = memberName(membersById.get(r.author_user_id), r.author_email || r.author_user_id);
            return (
              <div key={r.id} className="flex gap-2.5">
                <Avatar name={author} className="size-6" />
                <div className="min-w-0 flex-1">
                  <div className="text-xs text-faint">
                    <span className="font-medium text-muted">{author}</span> · {formatDateTime(r.created_at)}
                  </div>
                  <div className="text-sm text-fg">{r.body}</div>
                  {promote &&
                    (promote.promotedIds.has(r.id) ? (
                      <div className="text-xs text-faint">In the request&apos;s learnings</div>
                    ) : (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="-ml-2 mt-0.5"
                        disabled={busy}
                        onClick={() => void handlePromote(r.id, promote.dossierId)}
                      >
                        Promote to the request&apos;s learnings
                      </Button>
                    ))}
                </div>
              </div>
            );
          })}
          {canRecommend && (
            <div className="flex gap-2">
              <input
                className="h-9 min-w-0 flex-1 rounded-sm border border-border-strong bg-surface px-3 font-sans text-sm text-fg outline-none placeholder:text-faint focus:border-accent focus:ring-2 focus:ring-accent-soft"
                type="text"
                aria-label="Add a comment"
                placeholder="Add a comment"
                value={draft}
                disabled={busy}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void handleAdd();
                }}
              />
              <Button variant="secondary" disabled={busy || !draft.trim()} onClick={() => void handleAdd()}>
                Post
              </Button>
            </div>
          )}
          {error && <p className="m-0 text-sm text-danger">{error}</p>}
        </div>
      )}
    </div>
  );
}
