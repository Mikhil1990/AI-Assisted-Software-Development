import { Disclosure } from "./ui/disclosure";

type DiffLine = { text: string; kind: "add" | "del" | "hunk" | "ctx" };
type DiffFile = { path: string; added: number; removed: number; lines: DiffLine[] };

// A file boundary is a `diff --git a/... b/...` line, or a `--- `/`+++ ` header pair
// with no preceding `diff --git`. Anything not recognisable as one of those two shapes
// means the whole input is not a unified diff, and the caller falls back to `<pre>`.
function parseUnifiedDiff(text: string): DiffFile[] | null {
  const lines = text.split("\n");
  const hasDiffGit = lines.some((l) => l.startsWith("diff --git "));
  const hasHeaderPair = lines.some(
    (l, i) => l.startsWith("--- ") && lines[i + 1]?.startsWith("+++ "),
  );
  if (!hasDiffGit && !hasHeaderPair) return null;

  const files: DiffFile[] = [];
  let current: DiffFile | null = null;

  const pathFromHeader = (headerLine: string): string => {
    // "+++ b/path/to/file" or "+++ path/to/file" (also handles "/dev/null").
    const raw = headerLine.slice(4).trim();
    if (raw === "/dev/null") return raw;
    return raw.replace(/^[ab]\//, "");
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith("diff --git ")) {
      if (current) files.push(current);
      const match = line.match(/diff --git a\/(.+) b\/(.+)$/);
      current = { path: match ? match[2] : line.slice(11), added: 0, removed: 0, lines: [] };
      continue;
    }
    if (line.startsWith("--- ")) {
      // A header pair with no `diff --git` line starts a new file here.
      if (!hasDiffGit) {
        if (current) files.push(current);
        current = { path: "", added: 0, removed: 0, lines: [] };
      }
      continue;
    }
    if (line.startsWith("+++ ")) {
      if (current && !current.path) current.path = pathFromHeader(line);
      continue;
    }
    if (!current) {
      // Content before any recognised header — not a diff we can place in a file.
      continue;
    }
    if (line.startsWith("@@")) {
      current.lines.push({ text: line, kind: "hunk" });
    } else if (line.startsWith("+")) {
      current.added += 1;
      current.lines.push({ text: line, kind: "add" });
    } else if (line.startsWith("-")) {
      current.removed += 1;
      current.lines.push({ text: line, kind: "del" });
    } else if (line.startsWith("index ") || line.startsWith("new file mode") || line.startsWith("deleted file mode")) {
      // Git metadata lines — not shown as content.
      continue;
    } else {
      current.lines.push({ text: line, kind: "ctx" });
    }
  }
  if (current) files.push(current);

  return files.filter((f) => f.lines.length > 0 || f.path);
}

const DIFF_TONE: Record<DiffLine["kind"], string> = {
  add: "bg-success-soft text-success",
  del: "bg-danger-soft text-danger",
  hunk: "text-faint",
  ctx: "text-muted",
};

export default function UnifiedDiff({ diff }: { diff: string }) {
  const files = parseUnifiedDiff(diff);

  if (!files || files.length === 0) {
    return <pre className="m-0 whitespace-pre-wrap break-words rounded-md border border-border bg-surface p-4 font-mono text-[12.5px]">{diff}</pre>;
  }

  // Data-derived, identical for every viewer (VD3/VD10): open every file when there are
  // three or fewer, collapse them all when there are more.
  const allOpen = files.length <= 3;

  return (
    <div className="unified-diff">
      {files.map((file, i) => (
        <Disclosure
          key={`${file.path}:${i}`}
          open={allOpen}
          summaryClassName="font-mono"
          summary={`${file.path || "(unknown file)"} +${file.added} −${file.removed}`}
        >
          <pre className="m-0 max-h-[420px] overflow-auto whitespace-pre-wrap break-words p-3 font-mono text-xs">
            {file.lines.map((line, li) => (
              <div key={li} className={DIFF_TONE[line.kind]}>
                {line.text}
              </div>
            ))}
          </pre>
        </Disclosure>
      ))}
    </div>
  );
}
