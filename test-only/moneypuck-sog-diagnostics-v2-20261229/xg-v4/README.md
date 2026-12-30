# TEST_ONLY: nine-game xG input audit (2026-12-30)

Isolated diagnostic for run 52534458325. No source changes, no model changes,
no acceptance changes, no archive writes, no OddsPapi or network requests by
the scripts. All nine remain HOLD. Only this test-only directory is added.

Reproduce from the previously SHA-pinned 34+7 archive and sibling projection:
```sh
python xg-v4/audit.py --archive /path/to/MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip --projection run_projection.json --out /tmp/xg-v4-report.json
cmp /tmp/xg-v4-report.json xg-v4/report.json
python xg-v4/test_audit.py
```

The archive verifier checks 95 manifest members, original raw-audit replay,
and morning MoneyPuck SHA. The afternoon source SHA of the actual run is
different and its raw bytes are unavailable. The 195-record regression is
unchanged, with 160 exact archived xG pairs. 742 regulation attempts match
one-to-one. 13 class-only mismatches (10 MISS→SHOT, 3 SHOT→MISS) have the
same original xG as the previous HTML comparison. Two successor shots have
a uniquely linked previous event with conflicting category in MoneyPuck
and NHL, cross-checked against the immediately preceding NHL event. Eight
additional exact pairs have empty MP shot type and a populated NHL type.
A blank may be provider encoding or feature handling, not a proven xG error.
All 23 distinct rows sum to 1.75654 original xG, not a calculated error or
bound on the correction. Total nine-game original regulation xG is 52.82888.

NHL full-game counts would reconcile after class-only relabeling in 7/9.
The two others have one unmatched NHL OT shot each; no OT events enter
regulation xG. STL/WPG also has an afternoon-vs-morning official SOG
difference (WPG 32 vs 33). No count-only promotion is permitted.

MoneyPuck's public model description (https://moneypuck.com/about.htm)
discusses prior event type and shot type among model inputs. Its data page
(https://moneypuck.com/data.htm) supplies shot data. Neither establishes
the exact internal model artifact, preprocessing or feature vector for
these rows. Exact original xG values are retained; relabel-only delta
zero is an accounting identity, not a recalculation. All corrected xG
fields explicitly remain null. Next: obtain licensed/provider revised data,
compare exact event identities and feature changes, and validate on the
existing rejected/control cohort. Do not fill missing xG or weaken gates.
