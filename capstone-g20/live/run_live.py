"""Live run: 2 cases from live/cases.json, improved variant, <=20 model calls, <2.5 min.

Reuses eval.run_eval.execute_evaluation_run, so each case starts from the same git
revision, the trace goes to traces/<run_id>.jsonl and results to eval/results/.
"""
import json
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval import run_eval  # noqa: E402

MAX_CALLS = 20
MAX_SECONDS = 150


def main() -> int:
    wanted = [c["case_id"] for c in json.loads((ROOT / "live" / "cases.json").read_text())]
    if not 2 <= len(wanted) <= 3:
        print("Error: live/cases.json must list 2 or 3 cases.")
        return 1
    by_id = {c["case_id"]: c for c in run_eval.load_cases(str(ROOT))}
    missing = [w for w in wanted if w not in by_id]
    if missing:
        print(f"Error: unknown case ids in live/cases.json: {missing}")
        return 1
    cases = [by_id[w] for w in wanted]

    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()
    run_id = f"g20-live-{time.strftime('%Y%m%d-%H%M%S')}"
    print(f"Run ID: {run_id}  (improved variant, base {base[:12]})", flush=True)

    def on_timeout(signum, frame):
        raise TimeoutError(f"exceeded {MAX_SECONDS}s")

    signal.signal(signal.SIGALRM, on_timeout)
    signal.alarm(MAX_SECONDS)
    start = time.time()
    try:
        results = run_eval.execute_evaluation_run(str(ROOT), cases, base, "improved", run_id)
    except (TimeoutError, ValueError, OSError, RuntimeError) as e:
        print(f"Live run stopped: {e}")
        return 1
    finally:
        signal.alarm(0)

    calls = sum(r.get("model_calls") or 0 for r in results)
    for r in results:
        print(f"  {r['case_id']}: {'PASS' if r['success'] else 'FAIL'} "
              f"status={r['status']} calls={r['model_calls']} steps={r['steps']}")
    print(f"Total model calls: {calls} (limit {MAX_CALLS}); elapsed {time.time()-start:.0f}s")
    print(f"Trace: traces/{run_id}.jsonl")
    print(f"Run ID: {run_id}")
    if calls > MAX_CALLS:
        print("WARNING: call limit exceeded")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
