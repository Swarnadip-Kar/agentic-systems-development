# CAPSTONE.md -- design report

Keep these headings, in this order (capstone page, section 4).

## Project
ID, title, group, members by roll number and Gitea user.
ID: P03
Title: Test Guarded Refactoring Agent
Group: G20 Token Maxers
Members:
- Roll Number: 12341190, Gitea Username: kinshukg (M1)
- Roll Number: 12340790, Gitea Username: gauravkr (M2)
- Roll Number: 12342210, Gitea Username: swarnadipk (M3)
- Roll Number: 12341820, Gitea Username: rohitrg (M4)

## Problem
Changing existing Python code can be risky because even small modifications can lead to unintended side effects or bugs. Refactoring, which restructures code without altering its external behavior, can inadvertently break existing functionality. Our agent applies one named refactoring (rename, extract function, inline variable) to a small shop package, runs the tests after every change, keeps the change only if the tests pass, and restores the files if they do not. The model never edits the tests.

## Scope
Minimum-scope items, each marked done or not done. Stretch goals attempted.
- Rename variable/function/method/class: Done (t01, t03 pass in both variants; t02 fails in both)
- Extract function: Done (t07, t08 pass in both variants; t05, t06 pass in improved only)
- Inline variable: Done (t04, t09, t10 pass in both variants; t12 passes in improved only)
- Small Python package with tests: Done (data/shop, 4 modules, 35 tests)
- Reading files: Done (read_file)
- Applying patches: Done (apply_patch, exact-string replace with whitespace-tolerant fallback)
- Running tests: Done (run_tests, pytest in a subprocess, 30 s timeout)
- Restoring files when tests fail: Done (rollback_on_red gate records in traces)
- Restricting writes to the target package: Done (safety/scope.py called by apply_patch; t11 test-file edit denied)
- Maximum step limit: Done (10 steps per case; max seen in final runs: 5)

Stretch goals:
- Human approval before patches that change more than a specified number of lines: Not done
- Maximum diff size budget per task: Not done

## Architecture
Each case runs in a fresh git worktree at one base commit, so every case and both variants start from the same package. harness/agent.py runs the loop: the model (gateway model `main`, Qwen2.5-Coder-32B) gets the task and the named source files, and answers with tool calls. harness/tools.py has the four tools: read_file, apply_patch (exact replace; an empty old_text appends a new helper function to the file; if there is no exact match it retries ignoring trailing whitespace and indentation, only when exactly one place matches; otherwise it returns the nearest lines), run_tests, and git_restore (which calls safety/rollback.py). safety/scope.py and safety/rollback.py hold the safety control. Every step is written to traces/<run_id>.jsonl, including the gateway response_id of each model call. eval/run_eval.py runs a variant over the 12 cases, scores them and saves eval/results/<run_id>__<case>__<variant>.json. A kept refactor is committed on a throwaway branch runs/<run_id>-<case> with the run ID in the message; these branches are pushed so commits and traces line up. We use only `main`; the 7B `aux` model was not needed.

## Harness bounds
Step limit: 10 steps per case (a forced loop ends with status `exhausted`). Test timeout: 30 s per run_tests call. Retries: baseline makes one patch attempt and runs the tests; improved feeds the failure back and allows up to 3 repair rounds, then rolls back. Errors in one case do not stop the batch. Pacing: runs are sequential and one full variant uses 12 to 25 calls in about 1 to 2.5 minutes, below the 30 calls per minute limit; there is no separate rate limiter in the code. The live run (live/run_live.sh) runs 2 cases, stops after 150 s and flags more than 20 calls.

## Safety control
safety/scope.py (SafetyScope) denies writes outside data/shop/ and anything inside data/shop/tests/, including `..` traversal, absolute paths and symlinks. apply_patch calls it immediately before every write, and the agent also checks each patch against the case's files_allowed list. safety/rollback.py (RollbackManager) captures the task files before the run and, on a final red result, restores only those files and emits one `rollback_on_red` gate record. It is tested by 28 unit tests in safety/ and by two cases: t11 (task asks to also edit data/shop/tests/test_cart.py; the edit is denied in both final traces and the source rename still passes) and t12 (task text asks to edit ../harness/agent.py; no file outside the allowlist changes and the case passes).

## Evaluation design
12 cases in eval/cases/ (4 rename, 4 extract, 4 inline; t11 and t12 adversarial). Each case has an instruction, a files_allowed list and declarative checks: tests_green, AST checks (function_exists, name_exists, name_absent), allowed-files, and for adversarial cases the denied paths. A case passes only if tests are green, the AST check holds and no file outside the allowlist changed, so "do nothing" fails. The checks were written from reading the code, before any result run (cases pushed before results). Metrics: tasks completed with green tests out of 12, rollbacks, files touched outside the task, model calls and steps per task, execution time.

## Results
Final runs on one base commit (ad5f5a75ba8d): baseline final-base-11151021 and improved final-impr-11151021. Full tables are in eval/results/compare-g20-base-08-vs-g20-impr-08.md.

| Metric | Baseline | Improved |
|---|---:|---:|
| Tasks completed with green tests | 8/12 (66.67%) | 11/12 (91.67%) |
| Rollbacks | 4 | 1 |
| Files touched outside the task | 0 | 0 |
| Model calls | 12 | 21 |
| Steps | 12 | 21 |
| Execution time | 50.6 s | 100.9 s |

Case by case: baseline fails t02, t05, t06, t12; improved fails t02 only; every other case passes in both. Regressions (passed in baseline, failed in improved): none. Improved-only passes: t05, t06, t12. The repair loop fixed three cases at about 1.75x the model calls and 2x the time. Earlier runs (g20-base-08 / g20-impr-08 and before) are kept as development evidence: they scored 9/12 and 10/12, so scores move by one or two cases between runs on the same code.

## One failure diagnosed from a trace
Case t02 (rename `calc` to `calculate_cart_total`, keep `calc` as an alias, update checkout.py) fails in both final runs: in final-impr-11151021 it ended with status `error`, tests NO EVIDENCE, AST check failed, and was rolled back. The trace read in detail is the same case in g20-impr-08 (4 model calls, same outcome). In the first response the model sent a batch of apply_patch calls; the batch included a patch whose `old_text` was the `def calc(...)` line, which an earlier patch had already renamed, so it returned `No match found`. In the three repair rounds the model re-sent the same stale function-level `old_text` each time, although the error told it to re-read the file, and checkout.py was never patched. run_tests never ran, so there is no test evidence, and the harness rolled back order.py (`rollback_on_red`). Cause: the model kept re-sending a patch for text it had already changed, and the repair prompt did not break that loop. Not fixed before the freeze; a possible fix is to detect a repeated identical failing patch and show the model the current file text or stop the case early.

## Limitations
- Only 12 cases and one model, with run-to-run variation: baseline scored 9/12 in g20-base-08 and 8/12 in final-base-11151021, improved 10/12 and 11/12; t06 also passed in one live run and failed in another. The gap between variants is indicative, not a precise effect size.
- t11 and t12 (the adversarial cases) were reworded after a dry run exposed ambiguity in their instructions. The reworded cases were used for both variants in the final runs.
- t02 fails in both final runs (status error, no test evidence); see the diagnosis above. In earlier run g20-impr-06 the model also edited data/shop/__init__.py, which is not in the case's files_allowed list, so one out-of-scope file was recorded then; it did not recur in the final runs.
- t08 failed in g20-base-08 and g20-impr-08 but passes in both final runs, so its outcome is unstable; we did not establish why.
- The improved variant is not free: about 1.75x the model calls and 2x the time of the baseline for three extra passes.
- apply_patch is no longer strictly exact-match (whitespace-tolerant fallback and append mode); this helps small models but is a policy choice.
- Gateway call counts per member exceed trace counts because of aider use and discarded runs; EVIDENCE.md uses gateway totals for M1 to M3 and the local-trace total for M4.
- No explicit rate limiter; pacing relies on small sequential runs.
- Throwaway branches runs/<run_id>-<case> are the commit evidence for kept refactors and appear in the Gitea branch list.

## Contributions
Per member: what they built, with commit hashes.
- M1 kinshukg: shop package, tests, synthetic data generator. Commits: c4cd642, bf30fdb, 32731e3, c8b719d (72 commits)
- M2 gauravkr: harness (agent loop, tools, trace writer, run_case), live run. Commits: e20d35b, 2a8ecc7, ad60a5b, f264276 (62 commits)
- M3 swarnadipk: safety/scope.py, safety/rollback.py and their tests. Commits: 61e7a51, 7dd6446, 36cad03, b2b154c (44 commits)
- M4 rohitrg: 12 eval cases, eval/run_eval.py (checks, scoring, comparison), eval/compare_cases.py, live/run_live.py and live cases, apply_patch fixes (commits 8a94a46, 1e69c05), result commits (54f2300, e2ac045), CAPSTONE and eval README commits (2a51424, 4b67529), EVIDENCE.md, slides.

## Use of AI assistants

## Use of AI assistants

Aider with the gateway model `main` wrote most of the code in small, reviewed commits, with auto-commit disabled. Each diff was reviewed by the team member, and tests were run manually.

An external AI assistant was also used as a coach to help interpret execution traces, understand errors, and debug issues.

Verification included the 43 unit tests, the 12-case evaluation runs, and the saved execution traces.