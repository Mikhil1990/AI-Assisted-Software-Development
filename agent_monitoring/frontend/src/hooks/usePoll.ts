import { useEffect, useRef } from "react";

// ADR 0264 §1: the re-read a page runs while its work is live. One read at a time (a tick
// that finds the last read still running is skipped), backs off after failures (base → 6 s →
// 10 s, back to base on a success), and sends nothing while the tab is hidden — it reads once
// when the tab is shown again. `load` resolves on a good read and rejects on a failed one;
// what a failure shows is the caller's call.
const BACKOFF_MS = [6000, 10000];

export function usePoll(load: () => Promise<unknown>, active: boolean, baseMs: number): void {
  // The timer outlives renders, so it calls whatever `load` is current.
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    if (!active) return;
    let stopped = false;
    let timer: number | null = null;
    let inFlight = false;
    let failures = 0;

    const schedule = () => {
      if (stopped) return;
      const delay = failures === 0 ? baseMs : BACKOFF_MS[Math.min(failures, BACKOFF_MS.length) - 1];
      timer = window.setTimeout(tick, delay);
    };
    const tick = () => {
      timer = null;
      if (stopped || inFlight) return;
      if (document.hidden) return; // resumed by the visibility listener, not by a timer
      inFlight = true;
      loadRef.current()
        .then(() => {
          failures = 0;
        })
        .catch(() => {
          failures += 1;
        })
        .finally(() => {
          inFlight = false;
          schedule();
        });
    };
    const onVisible = () => {
      if (!document.hidden && timer === null && !inFlight) tick();
    };

    schedule();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      stopped = true;
      if (timer !== null) window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [active, baseMs]);
}
