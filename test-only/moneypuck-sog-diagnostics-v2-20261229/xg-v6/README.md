# TEST_ONLY – historical backup and whole-season source revision audit

Run 52534458325, artifact 18150451428, archive SHA256
6cf6bc7289cca90a6350b2814f6b841f99a3640b2dd296f08ebc3a76286249f1.
The actual archive was downloaded and verified against GitHub metadata.
31 JSON snapshots, 29 distinct source SHA values, 3258 record observations
(not distinct games). Target: 161 verified, 34 rejected. The workflow at
a6ff7ea563bd163eef4ec6dfe95a7e618e8e244d computes the source SHA but
uploads only data/moneypuck_xg/*.json, not the raw source ZIP. The exact
29 December afternoon ZIP is therefore not recovered from this backup.
Artifact expiry per GitHub: 2027-01-28 13:50 UTC.

Six rejected games had once been verified (0445,0447,0449,0450,0451,0452).
Four are in the nine-game v4 cohort. All six historical xG pairs, attempt
counts and full-game SOG match both current primary snapshots exactly.
This supports persistence of the original aggregates across datasets
and suggests changed official counts/validation inputs rather than an xG
aggregate revision; historical official source payloads are not recovered
here. This is not a correction or proof of the exact causal mechanism.

Season files contain 52,070 and 52,585 rows. All 52,070 old rows have an
exact within-game event-id and physical-identity match in the new file.
51,564 are unchanged across 124 columns; 506 differ only in shotID. The
new file adds 515 rows. Global shotID is not unique (506 and 446 repeated
occurrences respectively); use game-local event identity and exact
physical cross-check, not global shotID. There are no duplicate game/id
keys or incomplete identity keys in these two snapshots. No fuzzy join.
No change to the original xG or acceptance rules. All 34 and all nine HOLD.

MoneyPuck.com source files are SHA-pinned inside existing independent
test evidence:
- Library libfile_dcf7d6d4c5f48191af1c68c6d8897f8e
- Library libfile_916e0d72619881919613e3e9c7164810.
Backup obtained from the run artifact, not altered.
Reproduce:
```sh
python xg-v6/audit.py --old /path/to/old.zip --new /path/to/new.zip --backup /path/to/run-artifact.zip --out /tmp/v6.json
cmp /tmp/v6.json xg-v6/report.json
python xg-v6/test_audit.py
```
Proposed future change, NOT deployed: separately preserve actual download
bytes and their SHA in a test-only source receipt, with time, URL and
existing official payload SHA; validate re-download and exact event
pairing. No workflow, production, model, archive, schedules or gates
modified. No OddsPapi.
