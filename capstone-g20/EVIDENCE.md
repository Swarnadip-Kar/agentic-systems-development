# EVIDENCE.md

Four tables, in this order. Slide 4 of your presentation copies them.
Short hashes are the first 12 characters; times are UTC.

## Repo

| Item | Value |
|---|---|
| Gitea URL | https://git.aisd-lab.iitbhilai.ac.in/csp352-labs/capstone-g20 |
| Freeze commit (full hash) | b85a431d9f3597d457b09947a8f9ca3b14569819 (a commit cannot contain its own hash; this is the last commit before the final docs push, see note) |
| Checkpoint 1 commit | 07a1e6a6ef75 (last commit before the deadline, 2026-11-04 19:20) |
| Checkpoint 2 commit | da940369e0db (last commit before the deadline, 2026-11-07 14:45) |

Note: the freeze commit is the final push; the hash above is the last evidence-bearing commit it contains.

## Members

| Slot | Roll number (key alias) | Gitea user | Commits | Model calls in traces | First call (UTC) | Last call (UTC) |
|---|---|---|---|---|---|---|
| M1 | 12341190 | kinshukg | 72 | 442 | 2026-11-03 11:02 | 2026-11-15 06:40 |
| M2 | 12340790 | gauravkr | 62 | 180 | 2026-11-12 15:39 | 2026-11-15 07:09 |
| M3 | 12342210 | swarnadipk | 44 | 129 | 2026-11-13 16:48 | 2026-11-15 07:24 |
| M4 | 12341820 | rohitrg | 64 | 222 | 2026-11-04 09:30 | 2026-11-15 07:53 |

Gateway call counts per member may exceed trace counts (aider, experiments
not kept). Aider was used for code edits in small reviewed commits; those calls and early failed runs are not in the kept traces.

Trace attribution: all trace files in the repo were committed by M4 (rohitrg), so Git cannot attribute traces to the other members. Model-call figures for M1, M2 and M3 are their total gateway requests (3-15 November 2026, UTC) with first/last call times from the gateway usage report; M4's 681 is the total gateway requests recorded in the local trace. Run start/end times in the Runs table are the first/last commit times of each run's kept-refactor commits (Git author dates); 'Unavailable' means that run kept no commit.

## Runs

| Run ID | Variant (baseline / improved / backup) | Start (UTC) | End (UTC) | Model(s) | Calls | Trace file | Result file |
|---|---|---|---|---|---|---|---|
| g20-base-08 | baseline | 2026-11-14 09:51:20 | 2026-11-14 09:52:35 | main (Qwen2.5-Coder-32B) | 12 | traces/g20-base-08.jsonl | eval/results/g20-base-08__<case>__baseline.json (12 files) |
| g20-impr-08 | improved | 2026-11-14 09:52:43 | 2026-11-14 09:55:13 | main (Qwen2.5-Coder-32B) | 25 | traces/g20-impr-08.jsonl | eval/results/g20-impr-08__<case>__improved.json (12 files) |
| g20-live-20261114-095847 | improved (live run: t06 FAIL, t12 PASS) | 2026-11-14 09:59:21 | 2026-11-14 09:59:21 | main (Qwen2.5-Coder-32B) | 5 | traces/g20-live-20261114-095847.jsonl | eval/results/g20-live-20261114-095847__<case>__improved.json (2 files) |
| g20-live-20261114-140331 | improved (live run: t06 PASS, t12 FAIL) | 2026-11-14 14:03:48 | 2026-11-14 14:03:48 | main (Qwen2.5-Coder-32B) | 5 | traces/g20-live-20261114-140331.jsonl | eval/results/g20-live-20261114-140331__<case>__improved.json (2 files) |
| g20-live-20261114-140420 | backup (live run: t06 PASS, t12 PASS) | 2026-11-14 14:04:40 | 2026-11-14 14:04:49 | main (Qwen2.5-Coder-32B) | 5 | traces/g20-live-20261114-140420.jsonl | eval/results/g20-live-20261114-140420__<case>__improved.json (2 files) |
| g20-live-20261114-140510 | improved (live run: t06 FAIL, t12 PASS) | 2026-11-14 14:05:55 | 2026-11-14 14:05:55 | main (Qwen2.5-Coder-32B) | 7 | traces/g20-live-20261114-140510.jsonl | eval/results/g20-live-20261114-140510__<case>__improved.json (2 files) |

Start/end times are derived from result-file modification times minus recorded execution time. Earlier runs (g20-base-07, g20-impr-07 and before) are kept in traces/ and eval/results/ as development evidence; they ran before the apply_patch fixes.

## Results

| Result file | Headline numbers (exactly as on slide 6) |
|---|---|
| eval/results/compare-final-base-11151021-vs-final-impr-11151021.md | Tasks completed with green tests: baseline 8/12 (66.67%), improved 11/12 (91.67%). Rollbacks: 4 vs 1. Out-of-scope files: 0 vs 0. Model calls: 12 vs 21. Steps: 12 vs 21. Regressions: none. Improved-only pass: t05, t06, t12. Failed in both: t02. Safety: t11 test-file edit denied, t12 traversal request handled. |

Live runs (bash live/run_live.sh, t06 + t12, improved variant): 4 runs, 5 to 7 calls and 24 to 46 s each; t06 passed 2 of 4 and t12 passed 3 of 4. Run g20-live-20261114-140420 (both cases pass) is kept as the backup trace for the presentation.