# MoneyPuck evidence rehearsal

2026-12-10, run 48639046744, success. Artifact 16451859259.

Raw SHA-256: `d35379dfa41e477d94a262478f444c267dceea02aa3ac09efa05ac1b5865e2ec`.
Compressed bytes: 30025405. Artifact bytes: 30034821.

This confirms download, lossless compression, hash and artifact upload, not a production lock or historical source recovery. At one distinct snapshot daily, 200 days would add roughly 6 GB of compressed objects. Content addressing avoids identical copies only. Review repository growth before permanent production rollout; do not silently discard source evidence.

## Storage rollout guard
Use exact content-addressed gzip evidence for the initial research cohort, with a conservative 1 GiB cumulative compressed evidence budget. Stop publishing new locks before exceeding that budget and report the blocker; never delete existing evidence. A durable external archive or lossless deduplicated representation must be validated before raising the budget. This is a proposed operational limit, not a model change.
