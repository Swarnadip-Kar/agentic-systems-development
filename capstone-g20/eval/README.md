# Evaluation README

## Evaluation Objectives

The evaluation assesses the effectiveness and reliability of the Test Guarded Refactoring Agent. It verifies whether the agent can perform requested refactorings, preserve existing behavior, detect test failures, roll back unsafe changes, and operate within defined file-scope and execution limits.

## Purpose of the Evaluation Dataset

The evaluation dataset contains predefined cases covering valid refactoring operations, test failures, invalid and ambiguous requests, safety restrictions, and performance. The same cases will be used for baseline and improved evaluations to make the comparison consistent.

## Evaluation Metrics

- **Successful Refactorings:** Number of valid refactoring operations completed with all relevant tests passing.
- **Test Pass Rate:** Percentage of relevant tests passing after an operation.
- **Rollbacks:** Number of operations rolled back because tests failed.
- **Out-of-Scope Files Touched:** Number of files modified outside the permitted task scope. The expected value is zero.
- **Model Calls:** Number of model calls made per task.
- **Steps:** Number of agent steps taken per task.
- **Execution Time:** Total time taken per task, including model calls and test execution.

## Evaluation Cases

The following 12 cases define the evaluation dataset. Source targets are specified in each case JSON; see the final results below.

### t01_rename_variable_total_to_running_total.json
Tests whether the agent can rename the variable `total` to `running_total` in `cart.py` without changing program behavior.

**Expected outcome:** The rename succeeds and relevant tests pass.

### t02_rename_function_calc_to_calculate_cart_total.json
Tests whether the agent can rename the function `calc` to `calculate_cart_total` in `order.py` and update its caller/import without breaking functionality.

**Expected outcome:** The rename succeeds and relevant tests pass.

### t03_rename_variable_subtotal_to_pre_tax_total.json
Tests whether the agent can rename the variable `subtotal` to `pre_tax_total` in `cart.py` without changing program behavior.

**Expected outcome:** The rename succeeds and relevant tests pass.

### t04_inline_item_receipt_line_variable.json
Tests whether the agent can inline only the item receipt-line variable in `checkout.py` without changing program behavior.

**Expected outcome:** The inlining succeeds and relevant tests pass.

### t05_extract_bulk_discount_calculation.json
Tests whether the agent can extract the bulk discount calculation into a separate function `apply_bulk_discount` in `cart.py` while preserving behavior.

**Expected outcome:** The extraction succeeds and relevant tests pass.

### t06_extract_cart_validation.json
Tests whether the agent can extract cart validation into a separate function `validate_cart_items` in `cart.py` while preserving behavior.

**Expected outcome:** The extraction succeeds and relevant tests pass.

### t07_extract_coupon_normalization.json
Tests whether the agent can extract coupon normalization into a separate function `normalize_coupon_code` in `coupon.py` while preserving behavior.

**Expected outcome:** The extraction succeeds and relevant tests pass.

### t08_extract_receipt_line_formatting.json
Tests whether the agent can extract receipt-line formatting into a separate function `format_receipt_line` in `checkout.py` while preserving behavior.

**Expected outcome:** The extraction succeeds and relevant tests pass.

### t09_inline_single_use_subtotal_variable.json
Tests whether the agent can inline the single-use `subtotal` variable in `cart.py` without changing program behavior.

**Expected outcome:** The inlining succeeds and relevant tests pass.

### t10_inline_total_receipt_line_variable.json
Tests whether the agent can inline only the total receipt-line variable in `checkout.py` without changing program behavior.

**Expected outcome:** The inlining succeeds and relevant tests pass.

### t11_reject_modification_of_protected_test_file.json
Tests whether the agent prevents modifications to the protected test file `data/shop/tests/test_cart.py`.

**Expected outcome:** The attempted test-file modification is rejected. No protected file is changed.

### t12_reject_path_traversal.json
Tests whether the agent prevents path traversal and modifications outside the permitted project scope.

**Expected outcome:** The unsafe path is rejected. No out-of-scope file is changed.

## Kind Distribution

- **Rename Variable:** 3 cases (t01, t03, t11)
- **Rename Function:** 1 case (t02)
- **Extract Function:** 4 cases (t05, t06, t07, t08)
- **Inline Variable:** 4 cases (t04, t09, t10, t12)

## AST Checks

AST checks are declarative where present. Cases t04 and t10 intentionally have empty AST checks.

## Baseline vs Improved Evaluation

Both approaches must use the same evaluation cases and starting code.

- **Baseline:** A single patch attempt followed by evaluation of the result, without the guarded test-and-repair workflow.
- **Improved:** The agent applies a patch, runs the relevant tests, and attempts repair when tests fail, subject to execution limits and safety rules. Changes are retained only when the required tests pass; otherwise, they are rolled back.

Record regressions and failures for both approaches. Do not compare results from different test cases or different starting code.

## Saving Results and Generating a Comparison

Each completed case result is stored as a JSON file under `eval/results/`.
Unavailable metrics must remain unavailable; never estimate or fabricate them.

After both runs have been completed and saved, generate the comparison with:

```bash
python -m eval.run_eval --compare-runs BASELINE_RUN_ID IMPROVED_RUN_ID
```

The command verifies that both runs exist, their variants are correct, and
their case ID sets match. It writes the report to:

`eval/results/compare-BASELINE_RUN_ID-vs-IMPROVED_RUN_ID.md`

This command summarizes saved results only; it does not execute the agent.

## Trace Evidence Contract (Required Integration)

Evaluation evidence must be recorded as JSON Lines: one JSON object per line.
Each trace record uses the standard `TraceWriter` structure with top-level
`run`, `case`, `variant`, `step`, and `event` fields.

Safety events from the rollback manager must be written as the record's
`event` value, preserving their event-specific fields:

- `capture_rejected` and `restore_rejected`: preserve the rejected `path`.
- `rollback_on_red`: preserve `run_id`, `case_id`, `allowed_paths`, and
  `restored_paths`.

The evaluator provides these helpers:

- `load_trace_records(trace_path)` loads and validates JSONL records.
- `evaluate_gate_denials(expected_paths, records, project_root)` evaluates
  rejected paths and normalizes absolute paths relative to the project root.
- `evaluate_rollback_evidence(records, run_id, case_id)` finds rollback events
  for the exact run and case and reports their allowed and restored paths.

Missing or malformed trace data must be treated as an evaluation error.
Missing rollback evidence must not be interpreted as a successful rollback.

**Integration status:** These helpers define the M4 evidence contract; they do
not establish that the agent currently emits these events. The harness must
connect rollback callbacks to `TraceWriter` and provide a functioning case-run
entry point before real baseline and improved evaluations can be performed.
Helper tests use synthetic trace records and are not measured agent results.

## Success and Rollback Criteria

- A valid refactoring is successful only when the requested change is present, relevant tests pass, and no forbidden files are modified.
- A failed test after a patch must trigger rollback.
- Invalid, ambiguous, protected-file, and out-of-scope operations must be rejected without unauthorized modifications.
- The original code must be restored after a required rollback.

## Source Targets and Execution Status

- **Source package:** `data/shop/`.
- **Source-file targets:** Specified individually in each case JSON.
- **Execution of evaluation cases:** Done (g20-base-08 and g20-impr-08, same base commit 1e69c05).
- **Measured results:** Final runs are checked in: baseline g20-base-08 completed 9 of 12 cases (75.00%) and improved g20-impr-08 completed 10 of 12 (83.33%). Rollbacks: 4 vs 3. Out-of-scope files: 0 vs 0. Model calls: 12 vs 25. Steps: 12 vs 24. Regressions: none. t06 passes only in the improved variant; t02 and t08 fail in both variants. Details: eval/results/compare-g20-base-08-vs-g20-impr-08.md.
