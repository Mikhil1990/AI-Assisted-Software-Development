import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

// jsdom ships no window.matchMedia. Nav reads it to resolve the "system" theme (and to
// follow the OS while the tab is open), so without this every mount of the shell throws.
// Defaults to "light does not match", which keeps the pre-existing light default that the
// theme assertions in Nav.test.tsx are written against.
if (typeof window.matchMedia !== "function") {
  window.matchMedia = ((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia;
}

afterEach(() => {
  cleanup();
  // The CSRF cookie (and anything else a test set) must not leak into the next test —
  // api.ts reads it straight off document.cookie.
  document.cookie.split(";").forEach((entry) => {
    const name = entry.split("=")[0]?.trim();
    if (name) document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/;`;
  });
  // Same reasoning for the theme preference: Nav writes it on toggle, and a stored value
  // decides which theme a fresh mount renders. Leaking it makes theme assertions depend
  // on test order.
  localStorage.clear();
  delete document.documentElement.dataset.theme;
});
