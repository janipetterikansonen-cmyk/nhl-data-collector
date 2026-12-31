# MoneyPuck v15 — TEST_ONLY compatibility replay

No production authorization. No workflow dispatch, OddsPapi request, production data write, model or acceptance rule modification.

## Method
Pin main commit ead05c4a37e531dfd97718cb617125f4bea77718. The two YAML snapshots here are inert evidence, not installed workflows. SHA-256 verify before extracting the actual collector's check/team/game_id/load_shots/summarize definitions (and constants) and the entire merge Python heredoc. Run in isolated temporary directories using the 34 original rejected games and 7 controls. Original xG archive is from run 52534458325; fresh shots and NHL landing data are from the v13 evidence package. Results envelopes are reconstructed from verified landing bytes; odds scaffolding is entirely synthetic (287 fixed-price rows), never actual market data. The original source MoneyPuck shot bytes are unavailable; the archived xG summary is not a reconstruction of them.

For each of two archives (historical and fresh collector replay), run the unmodified merge Python with identical inputs twice, with and without the v14 diagnostic JSON in a separate test-only folder. Compare full per-fixture state, output CSV and quality JSON hashes, and input hashes. Negative test: misplaced sidecar in temporary data/moneypuck_xg fails with missing records key and no new output files; this is a single-path test in a clean sandbox, not proof of general filesystem containment.

## Results
- 41 games, 287 synthetic odds rows per merge replay.
- Historical full archive: 161 verified, 34 rejected; replayed target slice yields 6 verified and 35 rejected.
- Fresh collector replay: 7 verified, 34 rejected; merge reproduces these. Both collector archives would fail the existing overall rejection rule.
- Both merge pairs are byte-identical with and without sidecar; inputs unchanged.
- 2026020554 (original rejection) passes the fresh existing aggregate gate despite HOLD_EVENT_COVERAGE (NHL unresolved IDs 959 and 982; near match is only a hypothesis).
- 2026020614 (control) passes gate despite unmatched MP event and HOLD_EVENT_COVERAGE.
- Therefore 2/7 fresh gate-verified games have outstanding event coverage differences. Neither is newly approved or corrected here.
- This is not a full workflow execution or production integration test; the actual collector pure functions and merge code run offline with reconstructed results and synthetic odds. No xG substitution or release.
- 10 regression checks; repeat replay confirms deterministic report.

## Reproduction
From the parent of xg-v15 (with xg-v14 and its earlier diagnostic dependencies present), run:
```sh
python xg-v15/compat.py --old /path/to/MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip --artifact /path/to/run-artifact.zip --new /path/to/MoneyPuck_v13_uusi_lahdenaytto_41_TEST_ONLY_2026-12-31.zip --sidecar xg-v14/diagnostics_TEST_ONLY.json --out /tmp/mp-v15-new.json
cmp xg-v15/report.json /tmp/mp-v15-new.json
python xg-v15/test_compat.py
(cd xg-v15 && sha256sum -c SHA256SUMS)
```

Next suggested action: retain the event coverage check as an observational sidecar in the separately authorized 63-game prospective research. No new gate, schedule or production activation is implied.
