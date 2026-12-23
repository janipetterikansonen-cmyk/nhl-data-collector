# GitHub Contents API: fail-closed persistence (v1, 2026-12-23)

**Incident:** HTTP 422, `"sha" wasn't supplied`, when a create request
targeted an already-existing file. This is separate from MoneyPuck validation
and runner OS repeatability. Do not retry the same create request blindly.

## Mandatory procedure for Contents API writes

1. Confirm repository, branch and exact file path. Read that path on that branch
   before planning a mutation. A missing file is not inferred from arbitrary
   transport, permission or branch errors; confirm the branch exists.
2. Keep the fetched Git blob SHA (40 hex characters) and original bytes. For
   existing content verify bytes against the SHA; also calculate SHA-256 as an
   evidence checksum. Git blob SHA and SHA-256 are different.
3. Identical desired bytes: no-op after readback. Missing file: create without
   SHA only when creation was intended. Existing different bytes: update only
   if a mutable file, explicit edit authorized, and the original blob SHA still
   matches; send that exact SHA. Never treat a different existing evidence
   file as an update. Never substitute a newly discovered SHA for an older
   authorized edit.
4. 409/422/timeouts: re-read exact branch/path once to establish outcome.
   Identical intended bytes = verified convergence, otherwise HOLD. Do not
   issue a second PUT with a fresh SHA; independently review the conflict.
   Do not roll back by overwriting another writer.
5. On successful response, read the branch back and compare the entire file,
   Git blob SHA and SHA-256 before reporting success. Log outcome, path, branch
   and checksums, never tokens or secret contents. If verification fails, HOLD.

`scripts/github_safe_contents.py` implements this policy for single files
up to 1 MiB (inline Contents API readback). Larger files and multi-file
transactions must use the existing Git-based archive path, with non-force
push/CAS and byte verification. No forced push, delete or rewrite of locks,
raw evidence, receipts, hashes or results.

### CLI

Create-only (same bytes are idempotent):

```sh
python scripts/github_safe_contents.py --repo OWNER/REPO --branch BRANCH \
  --path PATH --file LOCAL_FILE --message "Describe intended create"
```

Authorized existing mutable file update: add `--expected-sha ORIGINAL_BLOB_SHA`
from the pre-edit fetch. Provide `GITHUB_TOKEN` through the secret environment
only; never put the token in a file/command argument. CLI exit 2 means HOLD.

### Agents / GitHub connector

For an assistant using the GitHub connector, follow the equivalent contract:
fetch_file with exact branch/path, retain the original blob SHA, compare bytes;
create_file only on confirmed absence, update_file only for an explicitly
authorized mutable edit using the captured SHA. On 409/422 or uncertain write
outcome fetch again and compare; never automatically overwrite divergent bytes.
Read back after a success. For multiple related files use a single Git commit
with expected branch head and non-force ref update, and verify exact files.

## Scope and tests

The research branch `audit/moneypuck-sog-20261216` contains the helper, 19
offline tests, and an isolated live Actions canary. The canary uses a unique
`data/audit/github-contents-TEST_ONLY/<run>-<attempt>.json` path and only
synthetic data; it verifies create, no-op, correct SHA update, stale SHA rejection,
a real competing update, and readback. It does not call OddsPapi or other
data services. Existing Git-push based pipelines do not use the affected
create-file API and are not changed by this patch. Production models, existing
research evidence, main branch and schedules remain unchanged. The helper does
not modify the GitHub connector itself; each new Contents API caller must use
the helper or the equivalent verified protocol.
