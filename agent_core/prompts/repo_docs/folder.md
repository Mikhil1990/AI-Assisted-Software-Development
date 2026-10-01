Document the folder `{{FOLDER}}/`.

Files (path, then its text; a long file arrives in numbered parts):
{{FILES}}

Reply with:
{"summary": "<one plain sentence: what this folder does>",
 "summary_sources": ["<path>", ...],
 "body_md": "<markdown; sections `## What each file owns` (one bullet per file, each ending with its [path]), `## Entry points` (commands, jobs, listeners, routes this folder starts, each with [path#Name]), `## Contracts it touches` (events, schemas, settings it defines or reads, each with [path#Name]); write `not found in code` under a section with nothing>"}
