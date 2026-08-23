import { Approval, Run } from "./types";

// No `vscode` import here on purpose: this is pure data logic (the client-side repo join
// task 02's Before-you-start #3 calls for, since Approval carries only run_id and this spec
// adds no repo-filter query parameter), kept separate from inboxPanel.ts so it can be
// exercised directly in a plain Node process, the same way apiClient.ts is in task 01/02's
// verification — inboxPanel.ts itself imports `vscode` and can only run inside the extension host.

function matchesRepo(repo: string, repoRoot: string): boolean {
  const repoBasename = repoRoot.split(/[\\/]/).filter(Boolean).pop() ?? repoRoot;
  return repo.includes(repoBasename);
}

/** Approvals whose run's repo matches the resolved workspace repo — a client-side join, since
 * Approval carries only run_id and /api/approvals has no repo filter (this spec adds no storage). */
export function filterApprovalsForRepo(approvals: Approval[], runs: Run[], repoRoot: string): Approval[] {
  const runIdToRepo = new Map(runs.map((r) => [r.run_id, r.repo]));
  return approvals.filter((a) => {
    const repo = runIdToRepo.get(a.run_id);
    return !!repo && matchesRepo(repo, repoRoot);
  });
}

/** Runs still in flight (`status === "running"`) for the resolved workspace repo — task 03's
 * stand-in for spec 05's not-yet-built `/api/activity` feed (see tasks/03 Before-you-start #1). */
export function filterRunsForRepo(runs: Run[], repoRoot: string): Run[] {
  return runs.filter((r) => r.status === "running" && matchesRepo(r.repo, repoRoot));
}
