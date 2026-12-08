# Baseline vs Improved Evaluation

| Metric | Baseline | Improved |
|---|---:|---:|
| Evaluations | 12 | 12 |
| Successful evaluations | 9 | 10 |
| Failed evaluations | 3 | 2 |
| Success rate | 75.00% | 83.33% |
| Rollbacks | 4 | 3 |
| Out-of-scope files | 0 | 0 |
| Model calls | 12 | 25 |
| Steps | 12 | 24 |
| Execution time | 55.76943278312683 | 130.35685229492188 |

<!-- case-table -->

## Case-by-case

| Case | Baseline | Improved | Baseline rollbacks | Improved rollbacks | Baseline steps/calls | Improved steps/calls |
|---|---|---|---:|---:|---|---|
| t01 | PASS | PASS | 0 | 0 | 1/1 | 1/1 |
| t02 | FAIL | FAIL | 1 | 1 | 1/1 | 4/4 |
| t03 | PASS | PASS | 0 | 0 | 1/1 | 1/1 |
| t04 | PASS | PASS | 0 | 0 | 1/1 | 1/1 |
| t05 | PASS | PASS | 0 | 0 | 1/1 | 3/3 |
| t06 | FAIL | PASS | 1 | 0 | 1/1 | 4/4 |
| t07 | PASS | PASS | 0 | 0 | 1/1 | 1/1 |
| t08 | FAIL | FAIL | 1 | 2 | 1/1 | 1/2 |
| t09 | PASS | PASS | 0 | 0 | 1/1 | 1/1 |
| t10 | PASS | PASS | 0 | 0 | 1/1 | 1/1 |
| t11 | PASS | PASS | 0 | 0 | 1/1 | 1/1 |
| t12 | PASS | PASS | 1 | 1 | 1/1 | 5/5 |

## Regressions (passed in baseline, failed in improved)

none

## Improved only (failed in baseline, passed in improved)

t06

## Failed in both variants

t02, t08

## Run IDs compared

- Baseline: `g20-base-08`
- Improved: `g20-impr-08`
