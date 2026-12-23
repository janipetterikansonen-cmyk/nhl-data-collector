# Repository operating instructions (research branch)

For every GitHub Contents API write, follow [the fail-closed persistence
procedure](docs/github-safe-contents.md). In particular: before editing, fetch
the exact branch/path and capture its blob SHA; only create a confirmed absent
file, treat identical bytes as a no-op, and update a different existing mutable
file only with explicit authorization and its original captured SHA. Never
automatically overwrite divergent research data, retry using a refreshed SHA,
force-push, or report a write successful without reading it back. 409/422 and
uncertain writes require readback and HOLD unless intended bytes already match.
Use `scripts/github_safe_contents.py` or the equivalent verified connector
procedure. Keep research changes isolated from main and production models;
do not consume OddsPapi credits for persistence tests.
