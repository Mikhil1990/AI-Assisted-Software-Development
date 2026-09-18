import { RotateCw } from "lucide-react";
import { ApiError, loginUrl } from "../api";
import { Button } from "@/components/ui/button";

const PERMISSION = "mt-6 rounded-lg border border-border bg-surface px-8 py-10 text-center";

function ReloadButton() {
  return (
    <Button size="sm" onClick={() => window.location.reload()}>
      <RotateCw className="size-3.5" aria-hidden />
      Reload
    </Button>
  );
}

// Signed-out and permission-denied are distinct server responses (task 02 step 8) and
// must render as distinct, explained states (task 03 step 6) — never a generic error
// banner and never an empty list.
export default function ErrorState({ error }: { error: unknown }) {
  if (error instanceof ApiError && error.status === 401) {
    return (
      <div className={PERMISSION}>
        <h2 className="m-0 mb-1.5 justify-center">Signed out</h2>
        <p className="m-0 mb-4 text-sm text-muted">Your session ended. Sign in again to continue.</p>
        <a className="inline-flex items-center justify-center rounded-pill bg-accent px-5 py-2 text-base font-semibold text-on-accent no-underline hover:bg-accent-hover hover:no-underline" href={loginUrl()}>
          Sign in
        </a>
      </div>
    );
  }
  // A 403 from `_check_csrf` (agent_monitoring/api.py) shares the status code with
  // org-membership denial but is a different failure: the session is fine, only the
  // CSRF round-trip failed. Collapsing both into "not a member" hid the real cause
  // during hosted-deployment verification (2026-08-26) — distinguish by message.
  if (error instanceof ApiError && error.status === 403 && /csrf/i.test(error.message)) {
    return (
      <div className={PERMISSION}>
        <h2 className="m-0 mb-1.5 justify-center">Action failed</h2>
        {/* The fix is a reload, so offer the reload rather than describing it. */}
        <p className="m-0 mb-4 text-sm text-muted">{error.message}</p>
        <ReloadButton />
      </div>
    );
  }
  // `_require_org_admin` also answers 403 ("Admin role required") to a member whose control
  // was hidden, or whose role changed mid-session — that is not "not a member".
  if (error instanceof ApiError && error.status === 403 && /admin/i.test(error.message)) {
    return (
      <div className={PERMISSION}>
        <h2 className="m-0 mb-1.5 justify-center">Only an admin can do that</h2>
        <p className="m-0 mb-4 text-sm text-muted">Ask an admin of this organization to make the change.</p>
      </div>
    );
  }
  if (error instanceof ApiError && error.status === 403) {
    return (
      <div className={PERMISSION}>
        <h2 className="m-0 mb-1.5 justify-center">You don&apos;t have access</h2>
        <p className="m-0 mb-4 text-sm text-muted">You&apos;re signed in, but not a member of this organization.</p>
      </div>
    );
  }
  if (error instanceof ApiError && error.status === 404) {
    return (
      <div className={PERMISSION}>
        <h2 className="m-0 mb-1.5 justify-center">Not found</h2>
        <p className="m-0 mb-4 text-sm text-muted">{error.message}</p>
      </div>
    );
  }
  // Anything else is unexpected, and a reload is the one thing a person can try.
  return (
    <div role="alert" className="flex flex-col items-start gap-2.5 rounded-md border border-danger-border bg-danger-soft px-4 py-3 text-sm text-fg">
      <span>{String(error instanceof Error ? error.message : error)}</span>
      <ReloadButton />
    </div>
  );
}
