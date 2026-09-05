import type { ReactElement, ReactNode } from "react";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { IdentityContext, type OrgIdentity } from "../identity";
import { ToastProvider } from "../components/Toast";
import type { Me } from "../types";

// A stubbed Response good enough for handleResponse()/request() in api.ts — every test
// that mocks `fetch` builds one of these rather than depending on jsdom's Response.
export function jsonResponse(body: unknown, init: { status?: number; ok?: boolean } = {}): Response {
  const status = init.status ?? 200;
  return {
    ok: init.ok ?? (status >= 200 && status < 300),
    status,
    statusText: `Status ${status}`,
    json: () => Promise.resolve(body),
  } as Response;
}

export function makeMe(overrides: Partial<Me> = {}): OrgIdentity {
  return {
    user_id: "user-1",
    org_id: "org-1",
    role: "admin",
    orgs: [{ id: "org-1", name: "Acme", role: "admin" }],
    ...overrides,
  } as OrgIdentity;
}

export function renderWithProviders(
  ui: ReactElement,
  { me = makeMe(), route = "/" }: { me?: OrgIdentity; route?: string } = {}
) {
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <MemoryRouter initialEntries={[route]}>
        <IdentityContext.Provider value={me}>
          <ToastProvider>{children}</ToastProvider>
        </IdentityContext.Provider>
      </MemoryRouter>
    );
  }
  return render(ui, { wrapper: Wrapper });
}

// Swaps global.fetch for a vi.fn() and restores the original on the returned cleanup —
// api.ts's thinness (a single request() choke point) is what makes this sufficient
// instead of MSW.
export function stubFetch(impl: (...args: Parameters<typeof fetch>) => ReturnType<typeof fetch>) {
  const fn = vi.fn(impl);
  vi.stubGlobal("fetch", fn);
  return fn;
}
