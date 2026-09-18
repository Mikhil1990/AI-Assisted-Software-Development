/** Loading placeholder rows. The shimmer keyframes live in styles.css; reduced-motion
 *  collapses the animation globally (tokens.css). */
const FADE = ["opacity-100", "opacity-80", "opacity-60", "opacity-40"];

export function SkeletonRows({ rows = 4 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-2.5 py-2" role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div
          key={i}
          className={`h-[38px] animate-shimmer rounded-sm bg-[linear-gradient(90deg,var(--skeleton-base)_25%,var(--skeleton-sheen)_50%,var(--skeleton-base)_75%)] bg-[length:200%_100%] ${FADE[i] ?? "opacity-30"}`}
        />
      ))}
    </div>
  );
}
