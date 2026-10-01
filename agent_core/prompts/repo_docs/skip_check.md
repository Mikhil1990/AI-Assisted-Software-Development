Repository `{{REPO}}`. Every file below sits under a folder its owner ticked, and each one
will be read in full to describe what the code does — unless you name it here as clearly
useless to read.

List a file ONLY when it is clearly one of these: a lockfile, generated output, a vendored
third-party copy, binary-like data (an image, an archive, a compiled file, a font), or a
minified bundle. When in doubt, do not list it — a file you do not name is read.
Never list source code, scripts, tests, configuration, build files or written docs.

Files (path, size in bytes, then its first lines):
{{FILES}}

Reply with:
{"skip": [{"path": "<exactly a path from the list above>", "reason": "<a few plain words: why reading it would not help>"}]}
Use {"skip": []} when nothing is clearly useless. Never write a secret or a configuration value in a reason.
