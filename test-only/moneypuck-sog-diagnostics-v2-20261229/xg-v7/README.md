# TEST_ONLY – historical official NHL SOG reconstruction
31 MoneyPuck backup snapshots from run 52534458325 are pinned in v6.
In this audit 18 official results file versions were retrieved directly
from immutable GitHub commits. Each complete UTF-8 byte stream was hashed
before projecting the 34 focus games; all 18 SHA-256 values match the
corresponding historical MoneyPuck results_sha256 exactly. Three full
files (Dec 3, 4, 5 morning) were additionally materialized and independently
verified using Python SHA-256 and Git blob hash, then the projection was
recomputed with verify_original. For the other 15, the SHA check was
performed during acquisition. Full original official files remain in Git
history; this directory stores the reduced projection and digest receipts.
The nested individual official_payload source SHA is retained, not claimed
to reconstruct the original HTTP response bytes.

427 sampled game observations, 34 distinct rejected games. Eight exhibit
changes in the archived official SOG between selected runs. Six had a
verified-to-rejected transition after first official counts matched the
unchanged MoneyPuck aggregates (four within the nine-game cohort); two
had initially missing MP data. For the 26 other games no official SOG
change was observed in the selected runs, NOT proof of no revision ever.
Three additional games (0531,0542,0554) differ between the Dec 29 morning
official source and the actual afternoon results snapshot. There is overlap
between these 3 and the 26, not the 8. All regulation results stay unchanged.
DET-COL passed through 31-25 -> 32-25 -> 32-26. These are aggregate-level
facts: exact historical shot-level MP and NHL PBP bytes are missing, so
the precise internal correction and corrected xG remain unproven.

The complete current raw provider sources are preserved in the two
previous TEST_ONLY Library inputs; no original archives edited.
No production workflow, model, approval gate, scheduler or OddsPapi
requests. Every game remains HOLD.

Reproduce from the test branch parent directory:
```sh
python xg-v7/audit.py --projection xg-v7/official-projection.json --backup /path/to/actual-backup.zip --parent xg-v6/report.json --old /path/to/old.zip --new /path/to/new.zip --out /tmp/v7.json
cmp /tmp/v7.json xg-v7/report.json
python xg-v7/test_audit.py
```
For raw-source verification, fetch data/general_results/latest.json at
each commit from official-projection.json, save as official-COMMIT.json,
and pass --local-originals DIRECTORY. verify_original aborts on a SHA,
record count, or projected-row discrepancy. It is not a production gate.
