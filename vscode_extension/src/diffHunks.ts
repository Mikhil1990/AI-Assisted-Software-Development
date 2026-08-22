/**
 * Minimal unified-diff parser — extracts, per file, which line numbers in the *new*
 * version were added/changed. Used to gutter-decorate exactly the lines the diff
 * actually touches, rather than guessing at line ranges: `agent-cli context`'s JSON
 * output already carries the full `git_diff` text, so this is real structured data,
 * not a fabrication over free-form report prose.
 */

export interface FileHunks {
  path: string;
  changedLines: number[]; // 1-based line numbers in the new file version
}

const NEW_FILE_HEADER_RE = /^\+\+\+ b\/(.+)$/;
const HUNK_HEADER_RE = /^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@/;

export function parseDiffHunks(diff: string): FileHunks[] {
  const files: FileHunks[] = [];
  let current: FileHunks | null = null;
  let newLineNo = 0;

  for (const line of diff.split("\n")) {
    const fileMatch = line.match(NEW_FILE_HEADER_RE);
    if (fileMatch) {
      current = { path: fileMatch[1], changedLines: [] };
      files.push(current);
      continue;
    }
    if (line.startsWith("+++ /dev/null")) {
      // A deletion — no "new file" lines to decorate for this diff entry.
      current = null;
      continue;
    }
    if (line.startsWith("---") || line.startsWith("+++")) {
      continue;
    }

    const hunkMatch = line.match(HUNK_HEADER_RE);
    if (hunkMatch) {
      newLineNo = parseInt(hunkMatch[1], 10);
      continue;
    }

    if (!current) continue;

    if (line.startsWith("+")) {
      current.changedLines.push(newLineNo);
      newLineNo++;
    } else if (line.startsWith(" ")) {
      newLineNo++;
    }
    // Lines starting with '-' were removed from the old file — they don't exist in
    // the new file, so they don't advance newLineNo and aren't decoration targets.
  }

  return files;
}
