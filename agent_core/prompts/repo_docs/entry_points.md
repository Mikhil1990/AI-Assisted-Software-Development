List the entry points of the repository: HTTP routes with a handler, and everything else that
starts work — commands, jobs, message listeners, scheduled tasks, environment variables that
switch behaviour.

Routes (method, route, handler file or empty):
{{ROUTES}}

Files (path, then the start of its text):
{{FILES}}

Reply with:
{"routes": [{"key": "<METHOD> <route>", "text": "<one line: what it does>", "source": "<path>"}],
 "others": [{"kind": "command|job|listener|env var|task", "name": "<name>", "text": "<one line: what it does>", "file": "<path>"}]}
Only include a route when its behaviour is visible in the files; skip it otherwise.
