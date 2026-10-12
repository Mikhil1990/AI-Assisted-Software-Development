import { useEffect, useRef, useState } from "react";
import { subscribeToChanges, type ChangeFrame } from "../api";
import { usePoll } from "./usePoll";

// Spec phase-b/99 (ADR 0265): a page re-reads when the org change stream names what it shows.
// While the stream is live it does not poll; while it is down it falls back to ADR 0264's
// `usePoll` at `fallbackMs`, and reads once when the stream comes back. One read at a time —
// a frame that lands during a read queues exactly one follow-up read.
export function useLiveRead(
  read: () => Promise<unknown>,
  match: (kind: ChangeFrame["kind"], key: string) => boolean,
  active: boolean,
  fallbackMs: number
): void {
  const readRef = useRef(read);
  readRef.current = read;
  const matchRef = useRef(match);
  matchRef.current = match;
  const [live, setLive] = useState(false);

  useEffect(() => {
    if (!active) return;
    let stopped = false;
    let inFlight = false;
    let again = false;
    let wasLive: boolean | null = null;

    const run = () => {
      if (stopped) return;
      if (inFlight) {
        again = true;
        return;
      }
      inFlight = true;
      readRef.current()
        .catch(() => undefined) // what a failure shows is the caller's call
        .finally(() => {
          inFlight = false;
          if (again) {
            again = false;
            run();
          }
        });
    };

    const unsubscribe = subscribeToChanges(
      (frame) => {
        if (frame === "reset" || matchRef.current(frame.kind, frame.key)) run();
      },
      (state) => {
        const isLive = state === "live";
        // Back from down: whatever changed while it was down was not announced.
        if (isLive && wasLive === false) run();
        wasLive = isLive;
        setLive(isLive);
      }
    );
    return () => {
      stopped = true;
      unsubscribe();
    };
  }, [active]);

  usePoll(read, active && !live, fallbackMs);
}
