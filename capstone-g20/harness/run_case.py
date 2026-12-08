import json
import argparse
import os
import subprocess
from harness.agent import Agent
from harness.tools import ShopTools
from safety.rollback import RollbackManager
from safety.scope import SafetyScope

def run_case(case, variant, run_id, trace_path=None):
    if variant not in ("baseline", "improved"):
        return {"error": "Unknown variant"}

    if trace_path is None:
        trace_path = os.path.join("traces", f"{run_id}_{variant}.jsonl")

    with open(case, "r", encoding="utf-8") as f:
        case_data = json.load(f)

    project_root = os.getcwd()
    allowed_paths = case_data.get("files_allowed", [])
    target_file = case_data.get("target_file")
    instruction = case_data.get("instruction")

    if not isinstance(allowed_paths, list) or not allowed_paths:
        return {"error": "Case must define non-empty files_allowed."}

    if not isinstance(target_file, str) or target_file not in allowed_paths:
        return {"error": "Case target_file must be included in files_allowed."}

    if not isinstance(instruction, str) or not instruction.strip():
        return {"error": "Case must define a non-empty instruction."}

    safety_scope = SafetyScope(project_root)

    for relative_path in allowed_paths:
        if not isinstance(relative_path, str) or not relative_path:
            return {"error": "files_allowed must contain valid relative paths."}

        absolute_path = os.path.join(project_root, relative_path)
        allowed, reason = safety_scope.is_safe_to_modify(absolute_path)
        if not allowed:
            return {"error": f"Unsafe allowed file {relative_path}: {reason}"}

        if not os.path.isfile(absolute_path):
            return {"error": f"Allowed file does not exist: {relative_path}"}

    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", *allowed_paths],
        cwd=project_root,
        capture_output=True,
        text=True,
        check=True,
    )
    if dirty.stdout.strip():
        return {
            "error": "Case files have pre-existing local changes; refusing to run: "
                     + dirty.stdout.strip()
        }

    target_path = os.path.join(project_root, target_file)

    with open(target_path, "r", encoding="utf-8") as source_file:
        source_context = source_file.read()

    agent = Agent(
        run_id,
        case_data["case_id"],
        variant,
        trace_path,
        case_data,
    )

    if variant == "baseline":
        result = agent.baseline_variant(instruction, source_context)
    else:
        result = agent.improved_variant(instruction, source_context)

    result["trace_path"] = trace_path
    return result


def main():
    parser = argparse.ArgumentParser(description="Run a case with a specific variant and run ID.")
    parser.add_argument("case_path", help="Path to the case JSON file.")
    parser.add_argument("variant", help="Variant identifier (baseline or improved).")
    parser.add_argument("run_id", help="Run identifier.")
    parser.add_argument("--trace-path", help="Path to the trace file (defaults to traces/<run_id>_<variant>.jsonl).")

    args = parser.parse_args()

    if not os.path.isfile(args.case_path):
        print(f"Error: Case file '{args.case_path}' does not exist.")
        return 1

    try:
        result = run_case(args.case_path, args.variant, args.run_id, args.trace_path)
        if "error" in result:
            print(f"Error: {result['error']}")
            return 1
        else:
            print(f"Case run successfully. Trace written to {result['trace_path']}.")
            print(f"Status: {result['status']}")
            print(f"Elapsed Time: {result['elapsed_time']} seconds")
            print(f"Model Call Count: {result['model_call_count']}")
            print(f"Tool Call Count: {result['tool_call_count']}")
            if result['commit_hash']:
                print(f"Commit Hash: {result['commit_hash']}")
            return 0
    except Exception as e:
        print(f"Error: {str(e)}")
        return 1

if __name__ == "__main__":
    main()
