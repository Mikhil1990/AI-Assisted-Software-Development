import type { ReactNode } from "react";
import Nav from "./Nav";
import CommandPalette from "./CommandPalette";
import RaiseRequestModal from "./RaiseRequestModal";

// The page column: also used by the boot screens, which render before the shell exists.
export const PAGE = "mx-auto max-w-[1440px] px-8 pb-12 pt-8 max-sm:px-4 max-sm:pb-8 max-sm:pt-5";

// The signed-in shell: skip link (first focusable element), the nav, `<main>`, and the two
// global overlays (palette, raise-a-request). The
// story harness (test/visual/story.tsx) renders this same component.
export default function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[200] focus:rounded-sm focus:border focus:border-border-strong focus:bg-surface focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:shadow-2"
      >
        Skip to content
      </a>
      <Nav />
      <main id="main" tabIndex={-1} className="min-w-0 flex-1 pt-12 outline-none md:ml-60 md:pt-0 rail:ml-16">
        <div className={PAGE}>{children}</div>
      </main>
      <CommandPalette />
      <RaiseRequestModal />
    </div>
  );
}
