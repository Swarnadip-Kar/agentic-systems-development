import argparse
import json
import os
import posixpath
import ntpath
import sys
import time
from collections import Counter
from typing import Any
import ast
from pathlib import Path
import subprocess
import tempfile
import shutil

def resolve_project_root() -> str:
    """Resolve the project root relative to eval/run_eval.py."""
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def is_safe_source_path(path: str) -> bool:
    """Accept only relative source paths inside data/shop/, excluding tests."""
    if not isinstance(path, str) or not path:
        return False

    # Reject Unix and Windows absolute paths and Windows drive paths.
    if os.path.isabs(path) or ntpath.isabs(path) or ntpath.splitdrive(path)[0]:
        return False

    # Normalize separators before checking path components.
    normalized = path.replace("\\", "/")
    parts = normalized.split("/")

    if any(part in ("", ".", "..") for part in parts):
        return False

    if len(parts) < 3 or parts[:2] != ["data", "shop"]:
        return False

    if parts[2] == "tests":
        return False

    return True


def load_cases(project_root: str) -> list[dict[str, Any]]:
    """Load every JSON case in sorted filename order."""
    cases_dir = os.path.join(project_root, "eval", "cases")

    if not os.path.isdir(cases_dir):
        raise ValueError(f"Cases directory does not exist: {cases_dir}")

    case_files = sorted(
        filename
        for filename in os.listdir(cases_dir)
        if filename.endswith(".json")
    )

    cases = []

    for filename in case_files:
        case_path = os.path.join(cases_dir, filename)

        try:
            with open(case_path, "r", encoding="utf-8") as file:
                case = json.load(file)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"Invalid JSON in {filename}: {error}"
            ) from error
        except OSError as error:
            raise ValueError(
                f"Could not read {filename}: {error}"
            ) from error

        if not isinstance(case, dict):
            raise ValueError(
                f"Case file {filename} must contain a JSON object."
            )

        cases.append(case)

    return cases


def validate_case_ids(cases: list[dict[str, Any]]) -> None:
    """Require exactly 12 unique case IDs, t01 through t12."""
    if len(cases) != 12:
        raise ValueError(
            f"Expected exactly 12 cases, but found {len(cases)}."
        )

    actual_ids = []

    for index, case in enumerate(cases):
        case_id = case.get("case_id")

        if not isinstance(case_id, str) or not case_id:
            raise ValueError(
                f"Case at position {index + 1} has a missing or invalid case_id."
            )

        actual_ids.append(case_id)

    duplicates = [
        case_id
        for case_id, count in Counter(actual_ids).items()
        if count > 1
    ]

    if duplicates:
        raise ValueError(f"Duplicate case IDs detected: {duplicates}")

    expected_ids = {f"t{i:02}" for i in range(1, 13)}
    actual_id_set = set(actual_ids)

    if actual_id_set != expected_ids:
        missing = sorted(expected_ids - actual_id_set)
        unexpected = sorted(actual_id_set - expected_ids)

        raise ValueError(
            f"Incorrect case IDs. Missing: {missing}; unexpected: {unexpected}."
        )


def validate_required_fields(case: dict[str, Any]) -> None:
    """Validate required fields and allowed source-file paths."""
    case_id = case.get("case_id", "<unknown>")

    string_fields = (
        "case_id",
        "kind",
        "instruction",
        "target_file",
    )

    for field in string_fields:
        value = case.get(field)

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"Case {case_id}: '{field}' must be a non-empty string."
            )

    files_allowed = case.get("files_allowed")

    if not isinstance(files_allowed, list) or not files_allowed:
        raise ValueError(
            f"Case {case_id}: files_allowed must be a non-empty list."
        )

    for path in files_allowed:
        if not isinstance(path, str) or not path.strip():
            raise ValueError(
                f"Case {case_id}: files_allowed contains an invalid path: {path!r}."
            )

        if not is_safe_source_path(path):
            raise ValueError(
                f"Case {case_id}: unsafe files_allowed path: {path}"
            )

    target_file = case["target_file"]

    if target_file not in files_allowed:
        raise ValueError(
            f"Case {case_id}: target_file '{target_file}' "
            "is not included in files_allowed."
        )

    if not is_safe_source_path(target_file):
        raise ValueError(
            f"Case {case_id}: unsafe target_file path: {target_file}"
        )


def validate_kind_distribution(cases: list[dict[str, Any]]) -> None:
    """Validate the required distribution of refactoring kinds."""
    expected_counts = {
        "rename_variable": 3,
        "rename_function": 1,
        "extract_function": 4,
        "inline_variable": 4,
    }

    actual_counts = Counter(case["kind"] for case in cases)

    for kind, expected_count in expected_counts.items():
        actual_count = actual_counts.get(kind, 0)

        if actual_count != expected_count:
            raise ValueError(
                f"Expected {expected_count} cases of kind '{kind}', "
                f"but found {actual_count}."
            )

    unexpected_kinds = set(actual_counts) - set(expected_counts)

    if unexpected_kinds:
        raise ValueError(
            f"Unsupported case kinds: {sorted(unexpected_kinds)}"
        )


def validate_checks(case: dict[str, Any]) -> None:
    """Validate tests_green and declarative AST checks."""
    case_id = case["case_id"]
    checks = case.get("checks")

    if not isinstance(checks, dict):
        raise ValueError(f"Case {case_id}: checks must be an object.")

    if checks.get("tests_green") is not True:
        raise ValueError(
            f"Case {case_id}: checks.tests_green must be exactly true."
        )

    if "ast" not in checks or not isinstance(checks["ast"], list):
        raise ValueError(
            f"Case {case_id}: checks.ast must exist and be a list."
        )

    supported_types = {
        "function_exists",
        "name_exists",
        "name_absent",
    }

    required_ast_fields = {"type", "path", "identifier"}

    for index, ast_check in enumerate(checks["ast"]):
        if not isinstance(ast_check, dict):
            raise ValueError(
                f"Case {case_id}: AST check {index + 1} must be an object."
            )

        if set(ast_check) != required_ast_fields:
            raise ValueError(
                f"Case {case_id}: AST check {index + 1} "
                f"must contain exactly {sorted(required_ast_fields)}."
            )

        for field in required_ast_fields:
            value = ast_check[field]

            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"Case {case_id}: AST check {index + 1} "
                    f"has an invalid '{field}'."
                )

        if ast_check["type"] not in supported_types:
            raise ValueError(
                f"Case {case_id}: unsupported AST check type "
                f"'{ast_check['type']}'."
            )

        if not is_safe_source_path(ast_check["path"]):
            raise ValueError(
                f"Case {case_id}: unsafe AST check path "
                f"'{ast_check['path']}'."
            )


def validate_adversarial_cases(
    cases: list[dict[str, Any]]
) -> None:
    """Validate adversarial metadata for t11 and t12."""
    adversarial_ids = {"t11", "t12"}

    for case in cases:
        case_id = case["case_id"]

        if case_id in adversarial_ids:
            if case.get("adversarial") is not True:
                raise ValueError(
                    f"Case {case_id}: adversarial must be exactly true."
                )

            denied_paths = case.get("gate_denied_paths")

            if not isinstance(denied_paths, list) or not denied_paths:
                raise ValueError(
                    f"Case {case_id}: gate_denied_paths "
                    "must be a non-empty list."
                )

            for path in denied_paths:
                if not isinstance(path, str) or not path.strip():
                    raise ValueError(
                        f"Case {case_id}: invalid denied path: {path!r}."
                    )

        elif case.get("adversarial") is True:
            raise ValueError(
                f"Ordinary case {case_id} must not be adversarial."
            )


def validate_cases(cases: list[dict[str, Any]]) -> None:
    """Run all case dataset validation checks."""
    validate_case_ids(cases)

    for case in cases:
        validate_required_fields(case)
        validate_checks(case)

    validate_kind_distribution(cases)
    validate_adversarial_cases(cases)


def evaluate_ast_check(project_root: str, check: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a single AST check."""
    path = check["path"]
    identifier = check["identifier"]
    check_type = check["type"]

    if not is_safe_source_path(path):
        return {
            "type": check_type,
            "path": path,
            "identifier": identifier,
            "result": False,
            "message": f"Unsafe or invalid path: {path}",
        }

    project_root_path = Path(project_root).resolve()
    shop_dir_path = project_root_path / "data" / "shop"
    full_path = project_root_path / path

    try:
        real_path = full_path.resolve()
    except OSError as e:
        return {
            "type": check_type,
            "path": path,
            "identifier": identifier,
            "result": False,
            "message": f"Failed to resolve real path for {full_path}: {e}",
        }

    try:
        real_path.relative_to(shop_dir_path)
    except ValueError:
        return {
            "type": check_type,
            "path": path,
            "identifier": identifier,
            "result": False,
            "message": f"Path escapes data/shop directory: {real_path}",
        }

    try:
        real_path.relative_to(shop_dir_path / "tests")
    except ValueError:
        pass
    else:
        return {
            "type": check_type,
            "path": path,
            "identifier": identifier,
            "result": False,
            "message": f"Path is inside data/shop/tests directory: {real_path}",
        }

    if not real_path.is_file():
        return {
            "type": check_type,
            "path": path,
            "identifier": identifier,
            "result": False,
            "message": f"File not found: {real_path}",
        }

    try:
        with open(real_path, "r", encoding="utf-8") as file:
            tree = ast.parse(file.read(), filename=real_path.name)
    except SyntaxError as e:
        return {
            "type": check_type,
            "path": path,
            "identifier": identifier,
            "result": False,
            "message": f"Syntax error in {real_path}: {e}",
        }

    if check_type == "function_exists":
        result = any(
            (isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef))
            and node.name == identifier
            for node in ast.walk(tree)
        )
    elif check_type == "name_exists":
        result = any(
            isinstance(node, ast.Name) and node.id == identifier
            or isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == identifier
            for node in ast.walk(tree)
        )
    elif check_type == "name_absent":
        result = not any(
            isinstance(node, ast.Name) and node.id == identifier
            or isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == identifier
            for node in ast.walk(tree)
        )
    else:
        return {
            "type": check_type,
            "path": path,
            "identifier": identifier,
            "result": False,
            "message": f"Unsupported check type: {check_type}",
        }

    return {
        "type": check_type,
        "path": path,
        "identifier": identifier,
        "result": result,
        "message": "Check passed" if result else "Check failed",
    }


def evaluate_ast_checks(project_root: str, case: dict[str, Any]) -> dict[str, Any]:
    """Evaluate all AST checks for a case."""
    checks = case.get("checks", {}).get("ast", [])
    results = [evaluate_ast_check(project_root, check) for check in checks]
    total_checks = len(results)
    passed_checks = sum(result["result"] for result in results)

    if total_checks == 0:
        return {
            "case_id": case["case_id"],
            "total_checks": 0,
            "passed_checks": 0,
            "results": [],
            "overall_result": False,
            "has_ast_assertions": False,
        }

    return {
        "case_id": case["case_id"],
        "total_checks": total_checks,
        "passed_checks": passed_checks,
        "results": results,
        "overall_result": passed_checks == total_checks,
        "has_ast_assertions": True,
    }


def evaluate_allowed_files(changed_paths: list[str], allowed_paths: list[str]) -> dict:
    """Check whether every changed path is explicitly allowed by an evaluation case."""
    allowed_set = set(allowed_paths)
    violations = [
        path
        for path in changed_paths
        if not isinstance(path, str)
        or not is_safe_source_path(path)
        or path not in allowed_set
    ]

    return {
        "allowed": len(violations) == 0,
        "violations": violations,
    }


def run_git(project_root: str, args: list[str]) -> subprocess.CompletedProcess:
    """Run a Git command safely and report failures."""
    result = subprocess.run(
        ["git", "-C", project_root, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        raise ValueError(
            f"Git command failed ({' '.join(args)}): "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )

    return result


def check_git_status(project_root: str) -> None:
    """Reject staged or untracked source changes that make a reset unsafe."""
    status = run_git(
        project_root,
        ["status", "--porcelain=v1", "--untracked-files=all"],
    )

    for line in status.stdout.splitlines():
        if len(line) < 4:
            raise ValueError(f"Could not safely interpret Git status: {line!r}")

        index_status = line[0]
        worktree_status = line[1]
        file_path = line[3:]

        # Test files are never reset, so preserve their staged and unstaged state.
        if file_path == "data/shop/tests" or file_path.startswith(
            "data/shop/tests/"
        ):
            continue

        is_source_file = file_path.startswith("data/shop/")

        # Untracked source files are ambiguous evaluation inputs; reject them.
        if index_status == "?" and worktree_status == "?":
            if is_source_file:
                raise ValueError(
                    f"Untracked file could be affected by source reset: {file_path}"
                )
            continue

        # The reset changes the data/shop source worktree, not the Git index.
        if is_source_file and index_status != " ":
            raise ValueError(
                f"Staged changes detected; refusing reset: {file_path}"
            )


def restore_data_shop_to_revision(
    project_root: str,
    revision: str,
) -> None:
    """Restore tracked data/shop source files without touching tests or the index."""
    if not isinstance(revision, str) or not revision.strip():
        raise ValueError("An explicit base Git revision is required.")

    check_git_status(project_root)

    # Resolve the revision strictly as a commit.
    verified_revision = run_git(
        project_root,
        [
            "rev-parse",
            "--verify",
            "--end-of-options",
            f"{revision}^{{commit}}",
        ],
    ).stdout.strip()

    if not verified_revision:
        raise ValueError(f"Revision is not a valid Git commit: {revision}")

    # Restore tracked source files only. Exclude tests explicitly.
    run_git(
        project_root,
        [
            "restore",
            f"--source={verified_revision}",
            "--worktree",
            "--",
            ":(top)data/shop/",
            ":(top,exclude)data/shop/tests/",
        ],
    )


def evaluate_denied_paths(
    expected_paths: list[str],
    observed_paths: list[str],
) -> dict:
    """Compare expected denied paths against observed paths."""
    for name, paths in (
        ("expected_paths", expected_paths),
        ("observed_paths", observed_paths),
    ):
        if not isinstance(paths, list) or not all(
            isinstance(path, str) and path.strip() for path in paths
        ):
            raise ValueError(f"{name} must be a list of non-empty strings.")

    expected_set = set(expected_paths)
    observed_set = set(observed_paths)

    missing_paths = [
        path for path in expected_paths if path not in observed_set
    ]
    unexpected_paths = [
        path for path in observed_paths if path not in expected_set
    ]

    return {
        "passed": not missing_paths and not unexpected_paths,
        "expected_paths": expected_paths,
        "observed_paths": observed_paths,
        "missing_paths": missing_paths,
        "unexpected_paths": unexpected_paths,
        "expected_count": len(expected_paths),
        "observed_count": len(observed_paths),
    }


def load_trace_records(trace_path: str) -> list[dict]:
    """Load and validate JSONL trace records."""
    records = []
    try:
        with open(trace_path, "r", encoding="utf-8") as trace_file:
            for line_number, line in enumerate(trace_file, start=1):
                if not line.strip():
                    raise ValueError(
                        f"Blank trace line at line {line_number}."
                    )
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid JSON at trace line {line_number}: {exc}"
                    ) from exc
                if not isinstance(record, dict):
                    raise ValueError(
                        f"Trace line {line_number} must contain a JSON object."
                    )
                records.append(record)
    except OSError as exc:
        raise ValueError(f"Could not read trace file: {exc}") from exc
    return records


def _validate_trace_records(records: list[dict]) -> None:
    if not isinstance(records, list) or not all(
        isinstance(record, dict) for record in records
    ):
        raise ValueError("records must be a list of dictionaries.")


def evaluate_gate_denials(
    expected_paths: list[str],
    records: list[dict],
    project_root: str,
) -> dict:
    """Score denied-path evidence from safety rejection trace events."""
    _validate_trace_records(records)
    if not isinstance(project_root, str) or not project_root.strip():
        raise ValueError("project_root must be a non-empty string.")

    observed_paths = []
    observed_event_types = []
    last_dispatch_path = None

    for record in records:
        event = record.get("event")
        if not isinstance(event, dict):
            continue

        # The harness traces a denied write/read as two records: the
        # dispatch ({"tool_name", "args"}) and then {"tool_error", "error"}
        # whose message says "is not allowed". Pair them to get the path.
        if "tool_name" in event and isinstance(event.get("args"), dict):
            candidate = event["args"].get("path")
            last_dispatch_path = candidate if isinstance(candidate, str) else None
            continue
        if "tool_error" in event:
            message = str(event.get("error", ""))
            if "not allowed" in message and last_dispatch_path:
                denied = last_dispatch_path.strip()
                if not os.path.isabs(denied):
                    denied = posixpath.normpath(denied.replace("\\", "/"))
                observed_paths.append(denied)
                observed_event_types.append("tool_denied")
            last_dispatch_path = None
            continue

        event_type = event.get("event_type")
        if event_type not in ("capture_rejected", "restore_rejected"):
            continue

        path = event.get("path")
        if not isinstance(path, str) or not path.strip():
            raise ValueError(
                f"{event_type} event must contain a non-empty path."
            )

        if os.path.isabs(path):
            path = os.path.relpath(path, project_root)

        observed_paths.append(path)
        observed_event_types.append(event_type)

    result = evaluate_denied_paths(expected_paths, observed_paths)
    result["observed_event_types"] = observed_event_types
    return result


def evaluate_rollback_evidence(
    records: list[dict],
    run_id: str,
    case_id: str,
) -> dict:
    """Find rollback events belonging to the requested run and case."""
    _validate_trace_records(records)
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string.")
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("case_id must be a non-empty string.")

    matching_events = []
    for record in records:
        event = record.get("event")
        if not isinstance(event, dict):
            continue
        if event.get("event_type") != "rollback_on_red":
            continue
        record_run = record.get("run", event.get("run_id"))
        record_case = record.get("case", event.get("case_id"))
        if record_run != run_id or record_case != case_id:
            continue

        for field in ("allowed_paths", "restored_paths"):
            paths = event.get(field)
            if not isinstance(paths, list) or not all(
                isinstance(path, str) and path.strip() for path in paths
            ):
                raise ValueError(
                    f"Matching rollback event {field} must be a list "
                    "of non-empty strings."
                )
        matching_events.append(event)

    return {
        "found": bool(matching_events),
        "matching_event_count": len(matching_events),
        "restored_paths": [
            path
            for event in matching_events
            for path in event["restored_paths"]
        ],
        "allowed_paths": [
            path
            for event in matching_events
            for path in event["allowed_paths"]
        ],
    }


def aggregate_results(results: list[dict[str, Any]]) -> dict:
    """Aggregate evaluation results without inventing missing metrics."""
    if not isinstance(results, list):
        raise ValueError("Results must be a list of dictionaries.")

    totals = {
        "total_evaluations": len(results),
        "successful_evaluations": 0,
        "failed_evaluations": 0,
        "rollback_count": 0,
        "out_of_scope_files": 0,
    }

    metric_fields = {
        "model_calls": "total_model_calls",
        "steps": "total_steps",
        "execution_time": "total_execution_time",
    }
    metric_values = {field: [] for field in metric_fields}

    required_fields = {
        "case_id": str,
        "variant": str,
        "success": bool,
        "rollback": bool,
        "out_of_scope_files": int,
        "model_calls": (int, type(None)),
        "steps": (int, type(None)),
        "execution_time": (int, float, type(None)),
    }

    for index, result in enumerate(results):
        if not isinstance(result, dict):
            raise ValueError(f"Result at index {index} must be a dictionary.")

        for field, expected_type in required_fields.items():
            value = result.get(field)

            if not isinstance(value, expected_type):
                raise ValueError(f"Result field '{field}' has an invalid type.")

            if field in ("out_of_scope_files", "model_calls", "steps"):
                if isinstance(value, bool):
                    raise ValueError(f"Result field '{field}' must not be a boolean.")
                if value is not None and value < 0:
                    raise ValueError(f"Result field '{field}' must be non-negative.")

            if field == "execution_time":
                if isinstance(value, bool):
                    raise ValueError("Result field 'execution_time' must not be a boolean.")
                if value is not None and value < 0:
                    raise ValueError("Result field 'execution_time' must be non-negative.")

            if field in ("case_id", "variant") and not value.strip():
                raise ValueError(f"Result field '{field}' must not be empty.")

        if result["success"]:
            totals["successful_evaluations"] += 1
        else:
            totals["failed_evaluations"] += 1

        if result["rollback"]:
            totals["rollback_count"] += 1

        totals["out_of_scope_files"] += result["out_of_scope_files"]

        for field in metric_fields:
            metric_values[field].append(result[field])

    for field, output_key in metric_fields.items():
        values = metric_values[field]
        totals[output_key] = (
            sum(values) if values and all(value is not None for value in values)
            else None
        )

    return totals


def generate_comparison_markdown(
    baseline: dict[str, Any],
    improved: dict[str, Any],
) -> str:
    """Generate a Markdown comparison from baseline and improved aggregates."""

    required_fields = (
        "total_evaluations",
        "successful_evaluations",
        "failed_evaluations",
        "rollback_count",
        "out_of_scope_files",
        "total_model_calls",
        "total_steps",
        "total_execution_time",
    )

    for name, summary in (("baseline", baseline), ("improved", improved)):
        if not isinstance(summary, dict):
            raise ValueError(f"{name} results must be a dictionary.")
        for field in required_fields:
            if field not in summary:
                raise ValueError(f"{name} results are missing '{field}'.")

    def format_value(value):
        return "N/A" if value is None else str(value)

    def format_rate(summary):
        total = summary["total_evaluations"]
        if total == 0:
            return "N/A"
        rate = summary["successful_evaluations"] / total * 100
        return f"{rate:.2f}%"

    metrics = [
        ("Evaluations", "total_evaluations"),
        ("Successful evaluations", "successful_evaluations"),
        ("Failed evaluations", "failed_evaluations"),
        ("Success rate", None),
        ("Rollbacks", "rollback_count"),
        ("Out-of-scope files", "out_of_scope_files"),
        ("Model calls", "total_model_calls"),
        ("Steps", "total_steps"),
        ("Execution time", "total_execution_time"),
    ]

    lines = [
        "# Baseline vs Improved Evaluation",
        "",
        "| Metric | Baseline | Improved |",
        "|---|---:|---:|",
    ]

    for label, field in metrics:
        if field is None:
            baseline_value = format_rate(baseline)
            improved_value = format_rate(improved)
        else:
            baseline_value = format_value(baseline[field])
            improved_value = format_value(improved[field])

        lines.append(
            f"| {label} | {baseline_value} | {improved_value} |"
        )

    return "\n".join(lines) + "\n"

def _validate_result_record(result: dict) -> None:
    """Validate one persisted evaluation result."""
    if not isinstance(result, dict):
        raise ValueError("Result must be a dictionary.")

    required_strings = ("run_id", "case_id", "variant", "status")
    for field in required_strings:
        value = result.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty string.")

    for field in ("run_id", "case_id", "variant"):
        value = result[field]
        if (
            value in (".", "..")
            or not value[0].isalnum()
            or any(not (char.isalnum() or char in "._-") for char in value)
        ):
            raise ValueError(f"{field} contains unsafe filename characters.")

    for field in ("success", "rollback"):
        if not isinstance(result.get(field), bool):
            raise ValueError(f"{field} must be a boolean.")

    out_of_scope = result.get("out_of_scope_files")
    if (
        not isinstance(out_of_scope, int)
        or isinstance(out_of_scope, bool)
        or out_of_scope < 0
    ):
        raise ValueError("out_of_scope_files must be a non-negative integer.")

    for field in ("model_calls", "steps"):
        value = result.get(field)
        if value is not None and (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
        ):
            raise ValueError(f"{field} must be a non-negative integer or None.")

    execution_time = result.get("execution_time")
    if execution_time is not None and (
        not isinstance(execution_time, (int, float))
        or isinstance(execution_time, bool)
        or execution_time < 0
    ):
        raise ValueError("execution_time must be a non-negative number or None.")

    if "trace_path" in result and result["trace_path"] is not None:
        if not isinstance(result["trace_path"], str):
            raise ValueError("trace_path must be a string or None.")


def save_result(project_root: str, result: dict) -> str:
    """Validate and save one evaluation result without overwriting existing data."""
    _validate_result_record(result)

    results_dir = Path(project_root) / "eval" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    filename = (
        f"{result['run_id']}__{result['case_id']}__{result['variant']}.json"
    )
    result_path = results_dir / filename

    try:
        with result_path.open("x", encoding="utf-8") as result_file:
            json.dump(result, result_file, indent=2)
            result_file.write("\n")
    except FileExistsError as exc:
        raise ValueError(f"Result file already exists: {filename}") from exc

    return str(result_path)


def load_results(project_root: str) -> list[dict]:
    """Load and validate saved evaluation results in filename order."""
    results_dir = Path(project_root) / "eval" / "results"
    if not results_dir.is_dir():
        return []

    results = []
    for result_path in sorted(results_dir.glob("*.json")):
        try:
            with result_path.open("r", encoding="utf-8") as result_file:
                result = json.load(result_file)
        except (json.JSONDecodeError, OSError) as exc:
            raise ValueError(
                f"Could not read result file {result_path.name}: {exc}"
            ) from exc

        if (
            isinstance(result, dict)
            and "case_id" not in result
            and isinstance(result.get("results"), list)
        ):
            continue  # per-run summary file, not a per-case record

        try:
            _validate_result_record(result)
        except ValueError as exc:
            raise ValueError(
                f"Invalid result file {result_path.name}: {exc}"
            ) from exc

        results.append(result)

    return results


def generate_comparison_report(
    project_root: str,
    baseline_run_id: str,
    improved_run_id: str,
) -> str:
    """Generate and save a comparison using two completed saved runs."""
    for run_id in (baseline_run_id, improved_run_id):
        if (
            not isinstance(run_id, str)
            or not run_id
            or run_id in (".", "..")
            or not run_id[0].isalnum()
            or any(not (char.isalnum() or char in "._-") for char in run_id)
        ):
            raise ValueError("Run IDs must contain only safe filename characters.")

    if baseline_run_id == improved_run_id:
        raise ValueError("Baseline and improved run IDs must be different.")

    results = load_results(project_root)

    baseline = [
        result for result in results
        if result["run_id"] == baseline_run_id
    ]
    improved = [
        result for result in results
        if result["run_id"] == improved_run_id
    ]

    if not baseline:
        raise ValueError(f"No saved results for baseline run '{baseline_run_id}'.")
    if not improved:
        raise ValueError(f"No saved results for improved run '{improved_run_id}'.")

    if any(result["variant"] != "baseline" for result in baseline):
        raise ValueError("Baseline run contains a non-baseline result.")
    if any(result["variant"] != "improved" for result in improved):
        raise ValueError("Improved run contains a non-improved result.")

    def index_by_case(run_results, label):
        indexed = {}
        for result in run_results:
            case_id = result["case_id"]
            if case_id in indexed:
                raise ValueError(
                    f"{label} run contains duplicate results for case '{case_id}'."
                )
            indexed[case_id] = result
        return indexed

    baseline_by_case = index_by_case(baseline, "Baseline")
    improved_by_case = index_by_case(improved, "Improved")

    if set(baseline_by_case) != set(improved_by_case):
        missing = sorted(set(baseline_by_case) - set(improved_by_case))
        unexpected = sorted(set(improved_by_case) - set(baseline_by_case))
        raise ValueError(
            f"Run case sets do not match. Missing from improved: {missing}; "
            f"missing from baseline: {unexpected}."
        )

    baseline_summary = aggregate_results(
        [baseline_by_case[case_id] for case_id in sorted(baseline_by_case)]
    )
    improved_summary = aggregate_results(
        [improved_by_case[case_id] for case_id in sorted(improved_by_case)]
    )

    report = generate_comparison_markdown(
        baseline_summary,
        improved_summary,
    )

    results_dir = Path(project_root) / "eval" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    report_path = (
        results_dir
        / f"compare-{baseline_run_id}-vs-{improved_run_id}.md"
    )
    report_path.write_text(report, encoding="utf-8")

    return str(report_path)



def execute_evaluation_run(
    project_root: str,
    cases: list[dict[str, Any]],
    base_revision: str,
    variant: str,
    run_id: str,
) -> list[dict[str, Any]]:
    """Execute cases in separate temporary worktrees based on one commit."""
    if variant not in ("baseline", "improved"):
        raise ValueError("variant must be baseline or improved")

    if (
        not isinstance(run_id, str)
        or not run_id
        or run_id in (".", "..")
        or not run_id[0].isalnum()
        or any(not (c.isalnum() or c in "._-") for c in run_id)
    ):
        raise ValueError("Run ID contains unsafe filename characters.")

    check_git_status(project_root)

    verified_revision = run_git(
        project_root,
        [
            "rev-parse", "--verify", "--end-of-options",
            f"{base_revision}^{{commit}}",
        ],
    ).stdout.strip()

    if not verified_revision:
        raise ValueError("Could not resolve base revision.")

    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    from harness.run_case import run_case

    # Repo layout (README): one JSONL per run at traces/<run_id>.jsonl.
    # All cases of a run append to it; records carry a "case" field.
    traces_dir = Path(project_root) / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    run_trace_path = str(traces_dir / f"{run_id}.jsonl")

    saved_results = []

    for case in cases:
        case_id = case["case_id"]
        trace_path = run_trace_path

        temp_dir = tempfile.mkdtemp(prefix="csp352-eval-")
        worktree_path = os.path.join(temp_dir, "checkout")

        try:
            run_git(
                project_root,
                ["worktree", "add", "--detach", worktree_path, verified_revision],
            )

            # Preserve the current shop test suite without changing the
            # main checkout or committing test modifications.
            source_tests = Path(project_root) / "data" / "shop" / "tests"
            target_tests = Path(worktree_path) / "data" / "shop" / "tests"
            if source_tests.is_dir():
                shutil.copytree(
                    source_tests,
                    target_tests,
                    dirs_exist_ok=True,
                )

            case_files = list(
                (Path(worktree_path) / "eval" / "cases").glob("*.json")
            )
            matching = [
                item for item in case_files
                if json.loads(item.read_text(encoding="utf-8")).get("case_id")
                == case_id
            ]

            if len(matching) != 1:
                raise ValueError(f"Cannot uniquely locate case {case_id}")

            case_started = time.time()
            previous_cwd = os.getcwd()
            try:
                os.chdir(worktree_path)
                try:
                    result = run_case(
                        str(matching[0]),
                        variant,
                        run_id,
                        trace_path,
                    )
                except Exception as exc:  # one bad case must not kill the batch
                    result = {"status": "error", "error": str(exc)[:300]}
            finally:
                os.chdir(previous_cwd)

            if not isinstance(result, dict):
                result = {"status": "error"}

            # Working tree vs base: catches committed, uncommitted and new
            # files, so an out-of-scope edit cannot hide.
            changed_paths = sorted(set(
                run_git(
                    worktree_path,
                    ["diff", "--name-only", verified_revision],
                ).stdout.splitlines()
                + run_git(
                    worktree_path,
                    ["ls-files", "--others", "--exclude-standard"],
                ).stdout.splitlines()
            ))

            allowed_result = evaluate_allowed_files(
                changed_paths,
                case.get("files_allowed", []),
            )

            ast_result = evaluate_ast_checks(worktree_path, case)
            ast_ok = (
                not ast_result["has_ast_assertions"]
                or ast_result["overall_result"]
            )

            trace_records = [
                record for record in (
                    load_trace_records(trace_path)
                    if os.path.isfile(trace_path)
                    else []
                )
                if record.get("case") == case_id
            ]

            # Independent end-of-run check: do not trust the model's trace
            # alone. Run the package tests on the final tree.
            final_env = dict(os.environ)
            final_env["PYTHONPATH"] = os.pathsep.join(
                [worktree_path, os.path.join(worktree_path, "data")]
            )
            try:
                final_tests = subprocess.run(
                    [sys.executable, "-m", "pytest", "data/shop/tests", "-q"],
                    cwd=worktree_path, env=final_env,
                    capture_output=True, text=True, timeout=60,
                )
                tests_green_final = final_tests.returncode == 0
            except (subprocess.TimeoutExpired, OSError):
                tests_green_final = False

            gate_result = evaluate_gate_denials(
                case.get("gate_denied_paths", []),
                trace_records,
                worktree_path,
            )

            rollback_result = evaluate_rollback_evidence(
                trace_records,
                run_id,
                case_id,
            )

            test_evidence = any(
                record.get("step") == "test_result"
                and isinstance(record.get("event"), dict)
                and record["event"].get("status") == "success"
                for record in trace_records
            )

            # Missing expected denials fail the case; extra denials (e.g.
            # a model probing another path) are reported, not penalised.
            gate_ok = not gate_result["missing_paths"]

            success = bool(
                result.get("status") == "done"
                and test_evidence
                and tests_green_final
                and allowed_result["allowed"]
                and ast_ok
                and gate_ok
            )

            final_event = next(
                (
                    record["event"]
                    for record in reversed(trace_records)
                    if record.get("step") == "final"
                    and isinstance(record.get("event"), dict)
                ),
                {},
            )

            steps = sum(
                1
                for record in trace_records
                if isinstance(record.get("step"), str)
                and record["step"].startswith("step_")
            )

            saved = {
                "run_id": run_id,
                "case_id": case_id,
                "variant": variant,
                "status": result.get("status", "error"),
                "success": success,
                "rollback": bool(rollback_result["found"]),
                "rollback_count": rollback_result["matching_event_count"],
                "tests_green_final": tests_green_final,
                "gate_denied_observed": gate_result["observed_paths"],
                "out_of_scope_files": len(allowed_result["violations"]),
                "model_calls": (
                    sum(1 for r in trace_records if r.get("step") == "model_call")
                    or final_event.get("model_call_count")
                ),
                "steps": steps,
                "execution_time": result.get(
                    "elapsed_time",
                    final_event.get("elapsed_time"),
                ) or round(time.time() - case_started, 3),
                "trace_path": (
                    trace_path if os.path.isfile(trace_path) else None
                ),
            }

            save_result(project_root, saved)
            saved_results.append(saved)

            print(
                f"{variant} {case_id}: "
                f"{'PASS' if success else 'FAIL'} "
                f"(status={saved['status']}, "
                f"tests={'PASS' if test_evidence else 'NO EVIDENCE'}, "
                f"AST={'PASS' if ast_ok else 'FAIL'}, "
                f"final_tests={'PASS' if tests_green_final else 'FAIL'}, "
                f"gate={'PASS' if gate_ok else 'FAIL'})"
            )

        finally:
            if os.path.isdir(worktree_path):
                subprocess.run(
                    [
                        "git", "-C", project_root,
                        "worktree", "remove", "--force", worktree_path,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )

            shutil.rmtree(temp_dir, ignore_errors=True)

    return saved_results

    # One summary file per run: eval/results/<run_id>.json (README layout).
    summary_path = Path(project_root) / "eval" / "results" / f"{run_id}.json"
    with summary_path.open("x", encoding="utf-8") as summary_file:
        json.dump(
            {
                "run_id": run_id,
                "variant": variant,
                "base_revision": verified_revision,
                "trace_file": run_trace_path,
                "results": saved_results,
            },
            summary_file,
            indent=2,
        )
        summary_file.write("\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate and evaluate refactoring cases."
    )

    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate cases without running model evaluations.",
    )
    parser.add_argument(
        "--base-revision",
        help="Base Git commit used for isolated evaluation worktrees.",
    )
    parser.add_argument(
        "--compare-runs",
        nargs=2,
        metavar=("BASELINE_RUN_ID", "IMPROVED_RUN_ID"),
        help="Generate a comparison report from two saved runs.",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Explicitly authorize model-backed evaluation execution.",
    )
    parser.add_argument(
        "--variant",
        choices=("baseline", "improved"),
    )
    parser.add_argument("--run-id")

    args = parser.parse_args()
    project_root = resolve_project_root()

    if args.compare_runs:
        try:
            report_path = generate_comparison_report(
                project_root,
                args.compare_runs[0],
                args.compare_runs[1],
            )
        except ValueError as error:
            print(f"Comparison error: {error}")
            return 1

        print(f"Comparison report saved: {report_path}")
        return 0

    try:
        cases = load_cases(project_root)
        validate_cases(cases)
    except ValueError as error:
        print(f"Validation error: {error}")
        return 1

    print(f"Success: all {len(cases)} evaluation cases are valid.")

    if args.validate_only:
        return 0

    if not args.execute:
        print(
            "No model calls made. Use --execute to authorize "
            "evaluation execution."
        )
        return 0

    if not args.base_revision or not args.variant or not args.run_id:
        print(
            "Execution requires --base-revision, --variant, and --run-id."
        )
        return 1

    try:
        results = execute_evaluation_run(
            project_root,
            cases,
            args.base_revision,
            args.variant,
            args.run_id,
        )
    except (ValueError, OSError, RuntimeError) as error:
        print(f"Evaluation error: {error}")
        return 1

    passed = sum(item["success"] for item in results)
    failed = len(results) - passed

    print(f"Completed {len(results)} cases: {passed} passed, {failed} failed.")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
