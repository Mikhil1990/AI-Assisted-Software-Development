import { ApiError, loginUrl } from "../api";

// Signed-out and permission-denied are distinct server responses (task 02 step 8) and
// must render as distinct, explained states (task 03 step 6) — never a generic error
// banner and never an empty list.
export default function ErrorState({ error }: { error: unknown }) {
  if (error instanceof ApiError && error.status === 401) {
    return (
      <div className="permission-state">
        <h2>Signed out</h2>
        <p>Your session ended. Sign in again to continue.</p>
        <a className="sign-in-button" href={loginUrl()}>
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
      <div className="permission-state">
        <h2>Action failed</h2>
        <p>{error.message} — try reloading the page and retrying.</p>
      </div>
    );
  }
  if (error instanceof ApiError && error.status === 403) {
    return (
      <div className="permission-state">
        <h2>You don&apos;t have access</h2>
        <p>You&apos;re signed in, but not a member of this organization.</p>
      </div>
    );
  }
  if (error instanceof ApiError && error.status === 404) {
    return (
      <div className="permission-state">
        <h2>Not found</h2>
        <p>{error.message}</p>
      </div>
    );
  }
  return <div className="error-banner">{String(error instanceof Error ? error.message : error)}</div>;
}
