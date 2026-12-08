"""Append case-by-case table, regression list and run IDs to a compare report.

Usage: python eval/compare_cases.py BASELINE_RUN_ID IMPROVED_RUN_ID
Reads saved eval/results/<run>__<case>__<variant>.json only. Nothing is estimated.
"""
import glob
import json
import sys
from pathlib import Path

MARK = "\n<!-- case-table -->\n"


def load(root, run_id):
    out = {}
    for f in sorted(glob.glob(str(root / "eval" / "results" / f"{run_id}__*__*.json"))):
        d = json.load(open(f))
        out[d["case_id"]] = d
    if not out:
        raise SystemExit(f"No results for run {run_id}")
    return out


def main(base_id, impr_id):
    root = Path(__file__).resolve().parent.parent
    b, i = load(root, base_id), load(root, impr_id)
    cases = sorted(set(b) & set(i))
    ok = lambda d: "PASS" if d["success"] else "FAIL"
    lines = [MARK, "## Case-by-case\n",
             "| Case | Baseline | Improved | Baseline rollbacks | Improved rollbacks | Baseline steps/calls | Improved steps/calls |",
             "|---|---|---|---:|---:|---|---|"]
    for c in cases:
        x, y = b[c], i[c]
        lines.append(f"| {c} | {ok(x)} | {ok(y)} | {x['rollback_count']} | {y['rollback_count']} | "
                     f"{x['steps']}/{x['model_calls']} | {y['steps']}/{y['model_calls']} |")
    reg = [c for c in cases if b[c]["success"] and not i[c]["success"]]
    gain = [c for c in cases if not b[c]["success"] and i[c]["success"]]
    both = [c for c in cases if not b[c]["success"] and not i[c]["success"]]
    lines += ["", "## Regressions (passed in baseline, failed in improved)\n",
              ", ".join(reg) if reg else "none", "",
              "## Improved only (failed in baseline, passed in improved)\n",
              ", ".join(gain) if gain else "none", "",
              "## Failed in both variants\n", ", ".join(both) if both else "none", "",
              "## Run IDs compared\n", f"- Baseline: `{base_id}`", f"- Improved: `{impr_id}`", ""]
    p = root / "eval" / "results" / f"compare-{base_id}-vs-{impr_id}.md"
    text = p.read_text() if p.exists() else "# Baseline vs Improved Evaluation\n"
    text = text.split(MARK)[0].rstrip("\n") + "\n"
    p.write_text(text + "\n".join(lines))
    print(f"Updated {p}")


if __name__ == "__main__":
    if len(sys.argv) != 2 + 1:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
