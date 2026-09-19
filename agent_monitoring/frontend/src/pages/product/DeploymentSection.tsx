import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Cloud } from "lucide-react";
import { fetchOrgPersonas, runReadCloud, type BaselineSectionRow } from "../../api";
import ErrorState from "../../components/ErrorState";
import { Button } from "@/components/ui/button";
import { useIdentity } from "../../identity";
import { SectionText } from "./sections";
import { CARD, CARD_BODY, CARD_HEAD, CARD_TITLE, LINE } from "./ui";

// unit R20 (ADR 0173 §2–§3): §07 "How it is deployed" is written from a read of the
// connected cloud and pipelines. The org admin or the ops owner (sre_ops) starts the read;
// everyone else sees the state in words (ADR 0166 §2). Signing §07 is the one confirm, and
// it happens where every other section is signed.
export function DeploymentSection({ orgId, productId, row, isAdmin }: {
  orgId: string;
  productId: string;
  row: BaselineSectionRow | undefined;
  isAdmin: boolean;
}) {
  const userId = useIdentity().user_id;
  const [isOpsOwner, setIsOpsOwner] = useState(false);
  const [queued, setQueued] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    fetchOrgPersonas(orgId)
      .then((slots) => setIsOpsOwner(slots.some((s) => s.persona === "sre_ops" && s.user_id === userId)))
      .catch(() => setIsOpsOwner(false));
  }, [orgId, userId]);
  const canRead = isAdmin || isOpsOwner;

  async function read() {
    setRunning(true);
    setError(null);
    try {
      await runReadCloud(orgId, productId);
      setQueued(true);
    } catch (e) {
      setError(e);
    } finally {
      setRunning(false);
    }
  }

  const signed = row?.status === "ratified" && row.ratified_against_version === row.version;
  return (
    <section id="deployment" className={CARD}>
      <div className={CARD_HEAD}>
        <Cloud className="size-4 text-muted" aria-hidden />
        <h2 className={`${CARD_TITLE} flex-1`}>How it is deployed</h2>
        {canRead && (
          <Button size="sm" onClick={read} disabled={running}>
            Read the cloud
          </Button>
        )}
      </div>
      <div className={CARD_BODY}>
        {!canRead && <p className={LINE}>The cloud is read by an admin or the ops owner.</p>}
        {queued && (
          <p className={LINE}>
            The read is queued. <Link to={`/orgs/${orgId}/activity`}>Follow it in Activity</Link>, then reload this
            page for the write-up.
          </p>
        )}
        {error ? <ErrorState error={error} /> : null}
        {!row ? (
          <p className={LINE}>The cloud has not been read yet.</p>
        ) : (
          <>
            <p className={LINE}>
              {signed
                ? `Signed by the ops owner (version ${row.version}).`
                : row.status === "ratified"
                  ? "Changed since the ops owner signed it — waiting for a new signature."
                  : "Waiting for the ops owner to sign it."}
            </p>
            <SectionText productId={productId} arc42Section="07" />
          </>
        )}
      </div>
    </section>
  );
}
