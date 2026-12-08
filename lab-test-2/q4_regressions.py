"""Q4: a regression report over repeated runs (Lab 9b).

Aider: ALLOWED for this question.

Lab 9b's regression_check compared pass rates. Here the report also
says which cases are flaky, and refuses to decide when a case does not
have enough runs.

Part A (graded): implement regression_report. Hidden tests check more
cases than the example below.

Part B (not graded, but required -- spend exactly 3 of your 5 live
calls here): run this file. It asks the model the same question three
times at temperature 0.7, turns each answer into a candidate row, and
prints regression_report against the fixed BASELINE rows.

Keep any code you use to try things out inside the
`if __name__ == "__main__":` block at the bottom.
"""
from live_client import get_client

BASELINE = [{"case": "prime17", "passed": True}, {"case": "prime17", "passed": True},
            {"case": "prime17", "passed": True}]


def regression_report(baseline_rows, candidate_rows, min_runs=2):
    """Compare two lists of run rows {"case": str, "passed": bool}.

    For each case, a variant's pass rate = passed runs / runs of that case
    in that variant. Consider every case that appears in EITHER list.
    Return a dict with exactly these keys (every list sorted):

    - "regressions":  cases where both variants have at least min_runs runs
                      and the candidate's pass rate is LOWER than the baseline's.
    - "improvements": cases where both have at least min_runs runs and the
                      candidate's pass rate is HIGHER.
    - "flaky":        cases where at least one variant has both a passed and
                      a failed run (regardless of min_runs).
    - "insufficient": cases where either variant has fewer than min_runs runs
                      (including 0 runs).
    - "verdict":      "ship" if there are no regressions and no insufficient
                      cases, otherwise "hold".

    A row whose "passed" is not exactly True or False (e.g. None, 1, "yes")
    is ignored, as if it were not there. A case can be in "flaky" and in
    one of the other lists at the same time.

    Example: baseline [a:T, a:T, b:T], candidate [a:T, a:F, b:T, b:T]
      -> regressions ["a"], improvements [], flaky ["a"],
         insufficient ["b"], verdict "hold"
    """
    from collections import defaultdict

    # Filter out invalid rows
    baseline_valid = [row for row in baseline_rows if row["passed"] in (True, False)]
    candidate_valid = [row for row in candidate_rows if row["passed"] in (True, False)]

    # Aggregate results
    baseline_counts = defaultdict(lambda: {"passed": 0, "total": 0})
    candidate_counts = defaultdict(lambda: {"passed": 0, "total": 0})

    for row in baseline_valid:
        baseline_counts[row["case"]]["passed"] += row["passed"]
        baseline_counts[row["case"]]["total"] += 1

    for row in candidate_valid:
        candidate_counts[row["case"]]["passed"] += row["passed"]
        candidate_counts[row["case"]]["total"] += 1

    # Initialize result lists
    regressions = []
    improvements = []
    flaky = []
    insufficient = []

    # Determine the set of all cases
    all_cases = set(baseline_counts.keys()).union(set(candidate_counts.keys()))

    for case in all_cases:
        baseline_passed = baseline_counts[case]["passed"]
        baseline_total = baseline_counts[case]["total"]
        candidate_passed = candidate_counts[case]["passed"]
        candidate_total = candidate_counts[case]["total"]

        # Check for flaky cases
        if (baseline_passed > 0 and baseline_total - baseline_passed > 0) or \
           (candidate_passed > 0 and candidate_total - candidate_passed > 0):
            flaky.append(case)

        # Check for insufficient runs
        if baseline_total < min_runs or candidate_total < min_runs:
            insufficient.append(case)
        else:
            # Calculate pass rates
            baseline_pass_rate = baseline_passed / baseline_total
            candidate_pass_rate = candidate_passed / candidate_total

            # Check for regressions and improvements
            if candidate_pass_rate < baseline_pass_rate:
                regressions.append(case)
            elif candidate_pass_rate > baseline_pass_rate:
                improvements.append(case)

    # Sort the lists
    regressions.sort()
    improvements.sort()
    flaky.sort()
    insufficient.sort()

    # Determine the verdict
    verdict = "ship" if not regressions and not insufficient else "hold"

    return {
        "regressions": regressions,
        "improvements": improvements,
        "flaky": flaky,
        "insufficient": insufficient,
        "verdict": verdict
    }


def run_live_demo():
    client = get_client()
    rows = []
    for _ in range(3):
        reply = client.chat.completions.create(
            model="main", temperature=0.7,
            messages=[{"role": "user", "content": "Is 17 a prime number? Answer only yes or no."}])
        answer = (reply.choices[0].message.content or "").strip().lower()
        rows.append({"case": "prime17", "passed": answer.startswith("yes")})
    print("candidate rows:", rows)
    print(regression_report(BASELINE, rows))


if __name__ == "__main__":
    run_live_demo()
