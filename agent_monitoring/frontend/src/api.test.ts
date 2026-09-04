import { afterEach, describe, expect, it, vi } from "vitest";
import { createOrg, fetchMe, rejectApproval } from "./api";
import { jsonResponse, stubFetch } from "./test/testUtils";

function setCsrfCookie(value = "csrf-token-abc") {
  document.cookie = `agent_platform_csrf=${value}; path=/`;
}

afterEach(() => {
  vi.unstubAllGlobals();
  delete (window as { __meBoot?: unknown }).__meBoot;
});

describe("request() — CSRF handling", () => {
  it("attaches the CSRF token as a header on a JSON POST", async () => {
    setCsrfCookie();
    const fetchMock = stubFetch(async () => jsonResponse({ id: "org-1", name: "Acme", created_at: "" }));

    await createOrg("Acme");

    const [, init] = fetchMock.mock.calls[0];
    const headers = init!.headers as Record<string, string>;
    expect(headers["X-CSRF-Token"]).toBe("csrf-token-abc");
    expect(init!.body instanceof FormData).toBe(false);
  });

  it("does NOT attach the CSRF token as a header on a FormData body — it goes in the body instead", async () => {
    setCsrfCookie();
    const fetchMock = stubFetch(async () => jsonResponse({ id: "a1", run_id: "r1" }));

    await rejectApproval("a1", "not ready");

    const [, init] = fetchMock.mock.calls[0];
    const headers = init!.headers as Record<string, string>;
    expect(headers["X-CSRF-Token"]).toBeUndefined();
    expect(init!.body).toBeInstanceOf(FormData);
    expect((init!.body as FormData).get("csrf_token")).toBe("csrf-token-abc");
    expect((init!.body as FormData).get("reason")).toBe("not ready");
  });

  it("preserves both Accept and X-CSRF-Token when the caller also passes a Content-Type header (api.ts:85-90 regression)", async () => {
    setCsrfCookie();
    const fetchMock = stubFetch(async () => jsonResponse({ id: "org-1", name: "Acme", created_at: "" }));

    await createOrg("Acme");

    const [, init] = fetchMock.mock.calls[0];
    const headers = init!.headers as Record<string, string>;
    expect(headers["Accept"]).toBe("application/json");
    expect(headers["Content-Type"]).toBe("application/json");
    expect(headers["X-CSRF-Token"]).toBe("csrf-token-abc");
  });
});

describe("request() — network failure shapes", () => {
  it("turns a timeout into ApiError(0)", async () => {
    stubFetch(async () => {
      throw new DOMException("The operation was aborted.", "TimeoutError");
    });

    await expect(createOrg("Acme")).rejects.toMatchObject({
      status: 0,
      message: "Request timed out after 20s",
    });
  });

  it("turns an offline / connection-refused failure into ApiError(0)", async () => {
    stubFetch(async () => {
      throw new TypeError("Failed to fetch");
    });

    await expect(createOrg("Acme")).rejects.toMatchObject({
      status: 0,
      message: "Network error — could not reach the server",
    });
  });
});

describe("handleResponse()", () => {
  it("extracts `detail` from a non-OK JSON error body", async () => {
    stubFetch(async () => jsonResponse({ detail: "org name already taken" }, { status: 400 }));

    await expect(createOrg("Acme")).rejects.toMatchObject({
      status: 400,
      message: "org name already taken",
    });
  });

  it("falls back to statusText when the non-OK error body isn't JSON", async () => {
    stubFetch(
      async () =>
        ({
          ok: false,
          status: 500,
          statusText: "Internal Server Error",
          json: () => Promise.reject(new Error("not json")),
        }) as Response
    );

    await expect(createOrg("Acme")).rejects.toMatchObject({
      status: 500,
      message: "Internal Server Error",
    });
  });

  it("resolves to undefined on a 204", async () => {
    stubFetch(async () => jsonResponse(null, { status: 204 }));

    await expect(createOrg("Acme")).resolves.toBeUndefined();
  });
});

describe("fetchMe()", () => {
  it("adopts window.__meBoot instead of issuing a new request", async () => {
    const fetchMock = stubFetch(async () => jsonResponse({ user_id: "x" }));
    window.__meBoot = Promise.resolve(jsonResponse({ user_id: "u1", org_id: "org-1", role: "admin", orgs: [] }));

    const me = await fetchMe();

    expect(me).toEqual({ user_id: "u1", org_id: "org-1", role: "admin", orgs: [] });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("falls back to a real request when the preload is absent or failed", async () => {
    const fetchMock = stubFetch(async () =>
      jsonResponse({ user_id: "u2", org_id: "org-2", role: "member", orgs: [] })
    );

    // No window.__meBoot set at all.
    const me1 = await fetchMe();
    expect(me1.user_id).toBe("u2");
    expect(fetchMock).toHaveBeenCalledTimes(1);

    // A preload that itself failed (offline at parse time).
    window.__meBoot = Promise.reject(new TypeError("Failed to fetch"));
    const me2 = await fetchMe();
    expect(me2.user_id).toBe("u2");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
