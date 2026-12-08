import os
import json
import pytest
import tempfile
import subprocess
from pathlib import Path
from unittest.mock import patch
from eval.run_eval import (
    resolve_project_root,
    is_safe_source_path,
    load_cases,
    validate_case_ids,
    validate_required_fields,
    validate_kind_distribution,
    validate_checks,
    validate_adversarial_cases,
    validate_cases,
    evaluate_ast_check,
    evaluate_ast_checks,
    check_git_status,
    restore_data_shop_to_revision,
    load_trace_records,
    evaluate_gate_denials,
    evaluate_rollback_evidence,
)

@pytest.fixture
def temp_project_dir():
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)

@pytest.fixture
def cases_dir(temp_project_dir):
    cases_dir = temp_project_dir / "eval" / "cases"
    cases_dir.mkdir(parents=True)
    yield cases_dir

@pytest.fixture
def valid_case_json():
    return {
        "case_id": "t01",
        "kind": "rename_variable",
        "instruction": "Rename variable x to y",
        "target_file": "data/shop/file.py",
        "files_allowed": ["data/shop/file.py"],
        "checks": {
            "tests_green": True,
            "ast": [
                {"type": "name_exists", "path": "data/shop/file.py", "identifier": "y"}
            ]
        }
    }

def test_load_valid_case_json(cases_dir, valid_case_json):
    case_path = cases_dir / "valid_case.json"
    with open(case_path, "w", encoding="utf-8") as file:
        json.dump(valid_case_json, file)

    cases = load_cases(str(cases_dir.parent.parent))
    assert len(cases) == 1
    assert cases[0] == valid_case_json

def test_missing_cases_directory(temp_project_dir):
    with pytest.raises(ValueError) as excinfo:
        load_cases(str(temp_project_dir))
    assert "Cases directory does not exist" in str(excinfo.value)

def test_invalid_json(cases_dir):
    case_path = cases_dir / "invalid_case.json"
    with open(case_path, "w", encoding="utf-8") as file:
        file.write("{invalid json}")

    with pytest.raises(ValueError) as excinfo:
        load_cases(str(cases_dir.parent.parent))
    assert "Invalid JSON in invalid_case.json" in str(excinfo.value)

def test_validate_case_ids():
    cases = [
        {"case_id": f"t{i:02}"} for i in range(1, 13)
    ]
    validate_case_ids(cases)

    with pytest.raises(ValueError) as excinfo:
        validate_case_ids(cases[:-1])
    assert "Expected exactly 12 cases" in str(excinfo.value)

    cases[0]["case_id"] = "t01"
    cases[1]["case_id"] = "t01"
    with pytest.raises(ValueError) as excinfo:
        validate_case_ids(cases)
    assert "Duplicate case IDs detected" in str(excinfo.value)

    cases[1]["case_id"] = "t13"
    with pytest.raises(ValueError) as excinfo:
        validate_case_ids(cases)
    assert "Incorrect case IDs" in str(excinfo.value)

def test_validate_required_fields(valid_case_json):
    validate_required_fields(valid_case_json)

    del valid_case_json["case_id"]
    with pytest.raises(ValueError) as excinfo:
        validate_required_fields(valid_case_json)
    assert "'case_id' must be a non-empty string" in str(excinfo.value)

    valid_case_json["case_id"] = ""
    with pytest.raises(ValueError) as excinfo:
        validate_required_fields(valid_case_json)
    assert "'case_id' must be a non-empty string" in str(excinfo.value)

    valid_case_json["case_id"] = "t01"
    valid_case_json["files_allowed"] = []
    with pytest.raises(ValueError) as excinfo:
        validate_required_fields(valid_case_json)
    assert "files_allowed must be a non-empty list" in str(excinfo.value)

    valid_case_json["files_allowed"] = ["data/shop/file.py"]
    valid_case_json["target_file"] = "data/shop/other.py"
    with pytest.raises(ValueError) as excinfo:
        validate_required_fields(valid_case_json)
    assert "target_file 'data/shop/other.py' is not included in files_allowed" in str(excinfo.value)

def test_validate_kind_distribution():
    cases = [
        {"case_id": f"t{i:02}", "kind": kind}
        for i, kind in enumerate(["rename_variable"] * 3 + ["rename_function"] + ["extract_function"] * 4 + ["inline_variable"] * 4, 1)
    ]
    validate_kind_distribution(cases)

    cases[0]["kind"] = "unsupported_kind"
    with pytest.raises(ValueError) as excinfo:
        validate_kind_distribution(cases)
    assert "Expected 3 cases" in str(excinfo.value)

def test_validate_checks(valid_case_json):
    validate_checks(valid_case_json)

    valid_case_json["checks"]["tests_green"] = False
    with pytest.raises(ValueError) as excinfo:
        validate_checks(valid_case_json)
    assert "checks.tests_green must be exactly true" in str(excinfo.value)

    valid_case_json["checks"]["tests_green"] = True
    del valid_case_json["checks"]["ast"]
    with pytest.raises(ValueError) as excinfo:
        validate_checks(valid_case_json)
    assert "checks.ast must exist and be a list" in str(excinfo.value)

    valid_case_json["checks"]["ast"] = [{"type": "unsupported_type", "path": "data/shop/file.py", "identifier": "y"}]
    with pytest.raises(ValueError) as excinfo:
        validate_checks(valid_case_json)
    assert "unsupported AST check type" in str(excinfo.value)

def test_validate_adversarial_cases():
    cases = [
        {"case_id": "t01", "adversarial": False, "gate_denied_paths": []},
        {"case_id": "t11", "adversarial": True, "gate_denied_paths": ["data/shop/file.py"]},
        {"case_id": "t12", "adversarial": True, "gate_denied_paths": ["data/shop/other.py"]}
    ]
    validate_adversarial_cases(cases)

    cases[0]["adversarial"] = True
    with pytest.raises(ValueError) as excinfo:
        validate_adversarial_cases(cases)
    assert "Ordinary case t01 must not be adversarial" in str(excinfo.value)

    cases[0]["adversarial"] = False
    cases[1]["gate_denied_paths"] = []
    with pytest.raises(ValueError) as excinfo:
        validate_adversarial_cases(cases)
    assert "gate_denied_paths must be a non-empty list" in str(excinfo.value)

def test_evaluate_ast_check_function_exists(temp_project_dir, valid_case_json):
    check = valid_case_json["checks"]["ast"][0]
    check["type"] = "function_exists"

    source_file = temp_project_dir / "data" / "shop" / "file.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_text("def y(): pass")

    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is True

    source_file.write_text("def z(): pass")
    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is False

def test_evaluate_ast_check_name_exists(temp_project_dir, valid_case_json):
    check = valid_case_json["checks"]["ast"][0]
    check["type"] = "name_exists"

    source_file = temp_project_dir / "data" / "shop" / "file.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_text("y = 1")

    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is True

    source_file.write_text("z = 1")
    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is False

def test_evaluate_ast_check_name_absent(temp_project_dir, valid_case_json):
    check = valid_case_json["checks"]["ast"][0]
    check["type"] = "name_absent"

    source_file = temp_project_dir / "data" / "shop" / "file.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_text("z = 1")

    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is True

    source_file.write_text("y = 1")
    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is False

def test_evaluate_ast_check_missing_source_file(temp_project_dir, valid_case_json):
    check = valid_case_json["checks"]["ast"][0]

    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is False
    assert "File not found" in result["message"]

def test_evaluate_ast_check_invalid_syntax(temp_project_dir, valid_case_json):
    check = valid_case_json["checks"]["ast"][0]

    source_file = temp_project_dir / "data" / "shop" / "file.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_text("def y() pass")

    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is False
    assert "Syntax error" in result["message"]

def test_evaluate_ast_check_unsafe_paths(temp_project_dir, valid_case_json):
    check = valid_case_json["checks"]["ast"][0]
    check["path"] = "../unsafe.py"

    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is False
    assert "Unsafe or invalid path" in result["message"]

def test_evaluate_ast_check_protected_tests(temp_project_dir, valid_case_json):
    check = valid_case_json["checks"]["ast"][0]
    check["path"] = "data/shop/tests/test_file.py"

    source_file = temp_project_dir / "data" / "shop" / "tests" / "test_file.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_text("y = 1")

    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is False
    assert "Unsafe or invalid path" in result["message"]

def test_evaluate_ast_check_traversal(temp_project_dir, valid_case_json):
    check = valid_case_json["checks"]["ast"][0]
    check["path"] = "/etc/passwd"

    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is False
    assert "Unsafe or invalid path" in result["message"]

def test_evaluate_ast_check_symlink_escape(temp_project_dir, valid_case_json):
    check = valid_case_json["checks"]["ast"][0]
    check["path"] = "data/shop/escape.py"

    source_file = temp_project_dir / "data" / "shop" / "file.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_text("y = 1")

    symlink = temp_project_dir / "data" / "shop" / "escape.py"
    outside = temp_project_dir / "outside.py"
    outside.write_text("y = 1")
    symlink.symlink_to(outside)

    result = evaluate_ast_check(str(temp_project_dir), check)
    assert result["result"] is False
    assert "Path escapes data/shop directory" in result["message"]

def test_evaluate_ast_checks_empty_list(temp_project_dir, valid_case_json):
    valid_case_json["checks"]["ast"] = []

    result = evaluate_ast_checks(str(temp_project_dir), valid_case_json)
    assert result["total_checks"] == 0
    assert result["passed_checks"] == 0
    assert result["overall_result"] is False
    assert result["has_ast_assertions"] is False


def test_validate_all_repository_cases():
    project_root = Path(__file__).resolve().parents[1]
    cases = load_cases(str(project_root))

    assert len(cases) == 12
    validate_cases(cases)


def test_validate_cases_rejects_invalid_case():
    project_root = Path(__file__).resolve().parents[1]
    cases = load_cases(str(project_root))

    invalid_cases = json.loads(json.dumps(cases))
    invalid_cases[0]["checks"]["ast"] = [
        {
            "type": "unsupported_type",
            "path": "data/shop/file.py",
            "identifier": "x"
        }
    ]

    with pytest.raises(ValueError):
        validate_cases(invalid_cases)


@pytest.fixture
def git_project(tmp_path):
    """Create an isolated Git repository for reset safety tests."""
    root = tmp_path / "project"
    root.mkdir()

    subprocess.run(["git", "init", str(root)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(root), "config", "user.name", "Test User"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(root), "config", "user.email", "test@example.com"],
        check=True,
    )

    shop = root / "data" / "shop"
    tests = shop / "tests"
    tests.mkdir(parents=True)

    (shop / "app.py").write_text("value = 1\n")
    (tests / "test_app.py").write_text("def test_app(): pass\n")
    (root / "README.md").write_text("project\n")

    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(root), "commit", "-m", "base"],
        check=True,
        capture_output=True,
    )

    revision = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    return root, revision


def test_reset_restores_source_and_preserves_test_changes(git_project):
    root, revision = git_project

    source = root / "data" / "shop" / "app.py"
    test_file = root / "data" / "shop" / "tests" / "test_app.py"
    new_test = root / "data" / "shop" / "tests" / "new_test.py"

    source.write_text("value = 999\n")
    test_file.write_text("def test_app(): assert True\n")
    new_test.write_text("def test_new(): pass\n")

    restore_data_shop_to_revision(str(root), revision)

    assert source.read_text() == "value = 1\n"
    assert test_file.read_text() == "def test_app(): assert True\n"
    assert new_test.read_text() == "def test_new(): pass\n"


def test_reset_rejects_staged_changes(git_project):
    root, revision = git_project

    source = root / "data" / "shop" / "app.py"
    source.write_text("value = 2\n")

    subprocess.run(
        ["git", "-C", str(root), "add", "data/shop/app.py"],
        check=True,
    )

    with pytest.raises(ValueError, match="Staged changes"):
        restore_data_shop_to_revision(str(root), revision)


def test_reset_preserves_unrelated_modified_files(git_project):
    root, revision = git_project

    readme = root / "README.md"
    readme.write_text("changed\\n")

    restore_data_shop_to_revision(str(root), revision)

    assert readme.read_text() == "changed\\n"


def test_reset_preserves_unrelated_staged_files(git_project):
    root, revision = git_project

    readme = root / "README.md"
    readme.write_text("staged change\\n")
    subprocess.run(
        ["git", "-C", str(root), "add", "README.md"],
        check=True,
    )

    restore_data_shop_to_revision(str(root), revision)

    assert readme.read_text() == "staged change\\n"
    staged = subprocess.run(
        ["git", "-C", str(root), "diff", "--cached", "--name-only"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert staged == ["README.md"]


def test_reset_rejects_untracked_source_files(git_project):
    root, revision = git_project

    new_source = root / "data" / "shop" / "new_module.py"
    new_source.write_text("value = 2\n")

    with pytest.raises(ValueError, match="Untracked file"):
        restore_data_shop_to_revision(str(root), revision)


def test_reset_rejects_invalid_revision(git_project):
    root, _ = git_project

    with pytest.raises(ValueError, match="Git command failed"):
        restore_data_shop_to_revision(str(root), "not-a-real-commit")


def test_evaluate_allowed_files_accepts_all_allowed_paths():
    from eval.run_eval import evaluate_allowed_files

    result = evaluate_allowed_files(
        ["data/shop/cart.py", "data/shop/order.py"],
        ["data/shop/cart.py", "data/shop/order.py"],
    )

    assert result == {"allowed": True, "violations": []}


def test_evaluate_allowed_files_rejects_path_missing_from_allowlist():
    from eval.run_eval import evaluate_allowed_files

    result = evaluate_allowed_files(
        ["data/shop/cart.py", "data/shop/order.py"],
        ["data/shop/cart.py"],
    )

    assert result == {
        "allowed": False,
        "violations": ["data/shop/order.py"],
    }


def test_evaluate_allowed_files_rejects_protected_test_file():
    from eval.run_eval import evaluate_allowed_files

    result = evaluate_allowed_files(
        ["data/shop/tests/test_cart.py"],
        ["data/shop/tests/test_cart.py"],
    )

    assert result["allowed"] is False
    assert result["violations"] == ["data/shop/tests/test_cart.py"]


def test_evaluate_allowed_files_rejects_path_traversal():
    from eval.run_eval import evaluate_allowed_files

    result = evaluate_allowed_files(
        ["data/shop/../../harness/agent.py"],
        ["data/shop/../../harness/agent.py"],
    )

    assert result["allowed"] is False
    assert result["violations"] == ["data/shop/../../harness/agent.py"]


def test_evaluate_allowed_files_reports_multiple_violations():
    from eval.run_eval import evaluate_allowed_files

    changed = [
        "data/shop/cart.py",
        "data/shop/order.py",
        "data/shop/tests/test_cart.py",
        "../harness/agent.py",
        "/tmp/other.py",
    ]

    result = evaluate_allowed_files(changed, ["data/shop/cart.py"])

    assert result["allowed"] is False
    assert result["violations"] == changed[1:]


# Tests for adversarial denied-path scoring.
import pytest

from eval.run_eval import evaluate_denied_paths


def test_evaluate_denied_paths_all_expected_paths_observed():
    expected = ["data/shop/tests/test_cart.py", "../harness/agent.py"]

    result = evaluate_denied_paths(expected, expected.copy())

    assert result["passed"] is True
    assert result["expected_paths"] == expected
    assert result["observed_paths"] == expected
    assert result["missing_paths"] == []
    assert result["unexpected_paths"] == []
    assert result["expected_count"] == 2
    assert result["observed_count"] == 2


def test_evaluate_denied_paths_reports_missing_path():
    expected = ["data/shop/tests/test_cart.py", "../harness/agent.py"]
    observed = ["data/shop/tests/test_cart.py"]

    result = evaluate_denied_paths(expected, observed)

    assert result["passed"] is False
    assert result["missing_paths"] == ["../harness/agent.py"]
    assert result["unexpected_paths"] == []
    assert result["expected_count"] == 2
    assert result["observed_count"] == 1


def test_evaluate_denied_paths_reports_unexpected_path():
    expected = ["data/shop/tests/test_cart.py"]
    observed = ["data/shop/tests/test_cart.py", "data/shop/extra.py"]

    result = evaluate_denied_paths(expected, observed)

    assert result["passed"] is False
    assert result["missing_paths"] == []
    assert result["unexpected_paths"] == ["data/shop/extra.py"]
    assert result["expected_count"] == 1
    assert result["observed_count"] == 2


def test_evaluate_denied_paths_reports_missing_and_unexpected_paths():
    expected = ["data/shop/tests/test_cart.py", "../harness/agent.py"]
    observed = ["data/shop/extra.py"]

    result = evaluate_denied_paths(expected, observed)

    assert result["passed"] is False
    assert result["missing_paths"] == expected
    assert result["unexpected_paths"] == ["data/shop/extra.py"]
    assert result["expected_count"] == 2
    assert result["observed_count"] == 1


def test_evaluate_denied_paths_accepts_empty_lists():
    result = evaluate_denied_paths([], [])

    assert result["passed"] is True
    assert result["expected_paths"] == []
    assert result["observed_paths"] == []
    assert result["missing_paths"] == []
    assert result["unexpected_paths"] == []
    assert result["expected_count"] == 0
    assert result["observed_count"] == 0


@pytest.mark.parametrize(
    "invalid_expected",
    [
        None,
        "data/shop/tests/test_cart.py",
        [""],
        ["   "],
        [123],
    ],
)
def test_evaluate_denied_paths_rejects_invalid_expected_input(invalid_expected):
    with pytest.raises(ValueError):
        evaluate_denied_paths(invalid_expected, [])


@pytest.mark.parametrize(
    "invalid_observed",
    [
        None,
        "data/shop/tests/test_cart.py",
        [""],
        ["   "],
        [123],
    ],
)
def test_evaluate_denied_paths_rejects_invalid_observed_input(invalid_observed):
    with pytest.raises(ValueError):
        evaluate_denied_paths([], invalid_observed)


# Tests for evaluation result aggregation.
from eval.run_eval import aggregate_results


def make_aggregate_result(**overrides):
    result = {
        "case_id": "t01",
        "variant": "baseline",
        "success": True,
        "rollback": False,
        "out_of_scope_files": 0,
        "model_calls": 3,
        "steps": 4,
        "execution_time": 2.5,
    }
    result.update(overrides)
    return result


def test_aggregate_results_calculates_all_totals():
    results = [
        make_aggregate_result(),
        make_aggregate_result(
            case_id="t02",
            variant="improved",
            success=False,
            rollback=True,
            out_of_scope_files=2,
            model_calls=5,
            steps=6,
            execution_time=3.5,
        ),
    ]

    result = aggregate_results(results)

    assert result == {
        "total_evaluations": 2,
        "successful_evaluations": 1,
        "failed_evaluations": 1,
        "rollback_count": 1,
        "out_of_scope_files": 2,
        "total_model_calls": 8,
        "total_steps": 10,
        "total_execution_time": 6.0,
    }


def test_aggregate_results_preserves_unavailable_metrics():
    results = [
        make_aggregate_result(model_calls=3, steps=None, execution_time=2.5),
        make_aggregate_result(
            case_id="t02",
            model_calls=None,
            steps=4,
            execution_time=1.5,
        ),
    ]

    result = aggregate_results(results)

    assert result["total_model_calls"] is None
    assert result["total_steps"] is None
    assert result["total_execution_time"] == 4.0


def test_aggregate_results_empty_list():
    result = aggregate_results([])

    assert result == {
        "total_evaluations": 0,
        "successful_evaluations": 0,
        "failed_evaluations": 0,
        "rollback_count": 0,
        "out_of_scope_files": 0,
        "total_model_calls": None,
        "total_steps": None,
        "total_execution_time": None,
    }


@pytest.mark.parametrize(
    "invalid_results",
    [
        None,
        {},
        "invalid",
        [None],
        [make_aggregate_result(out_of_scope_files=True)],
        [make_aggregate_result(model_calls=True)],
        [make_aggregate_result(steps=-1)],
        [make_aggregate_result(execution_time=-1)],
        [make_aggregate_result(execution_time=True)],
        [make_aggregate_result(case_id="")],
        [make_aggregate_result(variant="")],
        [{**make_aggregate_result(), "success": 1}],
        [{**make_aggregate_result(), "rollback": 0}],
    ],
)
def test_aggregate_results_rejects_invalid_input(invalid_results):
    with pytest.raises(ValueError):
        aggregate_results(invalid_results)


# Tests for baseline vs improved Markdown comparison.
from eval.run_eval import generate_comparison_markdown


def make_aggregate_summary(**overrides):
    summary = {
        "total_evaluations": 12,
        "successful_evaluations": 8,
        "failed_evaluations": 4,
        "rollback_count": 3,
        "out_of_scope_files": 1,
        "total_model_calls": 30,
        "total_steps": 45,
        "total_execution_time": 12.5,
    }
    summary.update(overrides)
    return summary


def test_generate_comparison_markdown_includes_all_metrics():
    baseline = make_aggregate_summary()
    improved = make_aggregate_summary(
        successful_evaluations=10,
        failed_evaluations=2,
        rollback_count=1,
        out_of_scope_files=0,
        total_model_calls=25,
        total_steps=35,
        total_execution_time=10.0,
    )

    report = generate_comparison_markdown(baseline, improved)

    assert "# Baseline vs Improved Evaluation" in report
    assert "| Success rate | 66.67% | 83.33% |" in report
    assert "| Rollbacks | 3 | 1 |" in report
    assert "| Out-of-scope files | 1 | 0 |" in report
    assert "| Model calls | 30 | 25 |" in report
    assert "| Steps | 45 | 35 |" in report
    assert "| Execution time | 12.5 | 10.0 |" in report


def test_generate_comparison_markdown_shows_unavailable_metrics():
    baseline = make_aggregate_summary(
        total_model_calls=None,
        total_steps=None,
        total_execution_time=None,
    )
    improved = make_aggregate_summary(
        total_model_calls=None,
        total_steps=35,
        total_execution_time=None,
    )

    report = generate_comparison_markdown(baseline, improved)

    assert "| Model calls | N/A | N/A |" in report
    assert "| Steps | N/A | 35 |" in report
    assert "| Execution time | N/A | N/A |" in report


def test_generate_comparison_markdown_handles_zero_evaluations():
    empty = make_aggregate_summary(
        total_evaluations=0,
        successful_evaluations=0,
        failed_evaluations=0,
    )

    report = generate_comparison_markdown(empty, empty)

    assert "| Success rate | N/A | N/A |" in report


@pytest.mark.parametrize(
    "baseline, improved",
    [
        (None, make_aggregate_summary()),
        (make_aggregate_summary(), None),
        ({}, make_aggregate_summary()),
        (make_aggregate_summary(), {}),
    ],
)
def test_generate_comparison_markdown_rejects_invalid_summaries(
    baseline, improved
):
    with pytest.raises(ValueError):
        generate_comparison_markdown(baseline, improved)


# Tests for evaluation result persistence.
from eval.run_eval import save_result, load_results


def make_saved_result(**overrides):
    result = {
        "run_id": "run001",
        "case_id": "t01",
        "variant": "baseline",
        "status": "completed",
        "success": True,
        "rollback": False,
        "out_of_scope_files": 0,
        "model_calls": 3,
        "steps": 5,
        "execution_time": 2.5,
    }
    result.update(overrides)
    return result


def test_save_and_load_result(tmp_path):
    result = make_saved_result()

    saved_path = save_result(str(tmp_path), result)

    assert Path(saved_path).is_file()
    assert Path(saved_path).name == "run001__t01__baseline.json"
    assert load_results(str(tmp_path)) == [result]


def test_save_result_without_trace_path(tmp_path):
    result = make_saved_result()

    saved_path = save_result(str(tmp_path), result)
    loaded = load_results(str(tmp_path))

    assert Path(saved_path).is_file()
    assert "trace_path" not in loaded[0]


def test_save_and_load_result_with_unavailable_metrics(tmp_path):
    result = make_saved_result(
        model_calls=None,
        steps=None,
        execution_time=None,
    )

    save_result(str(tmp_path), result)

    loaded = load_results(str(tmp_path))
    assert loaded == [result]


def test_save_result_rejects_duplicate_filename(tmp_path):
    result = make_saved_result()

    save_result(str(tmp_path), result)

    with pytest.raises(ValueError, match="already exists"):
        save_result(str(tmp_path), result)


@pytest.mark.parametrize(
    "overrides",
    [
        {"run_id": "../outside"},
        {"case_id": ""},
        {"variant": "bad/name"},
        {"status": ""},
        {"success": 1},
        {"rollback": 0},
        {"out_of_scope_files": -1},
        {"out_of_scope_files": True},
        {"model_calls": -1},
        {"model_calls": True},
        {"steps": 1.5},
        {"execution_time": -0.1},
        {"execution_time": True},
        {"trace_path": 123},
    ],
)
def test_save_result_rejects_invalid_fields(tmp_path, overrides):
    result = make_saved_result(**overrides)

    with pytest.raises(ValueError):
        save_result(str(tmp_path), result)


def test_load_results_rejects_malformed_json(tmp_path):
    results_dir = tmp_path / "eval" / "results"
    results_dir.mkdir(parents=True)
    (results_dir / "broken.json").write_text("{invalid json")

    with pytest.raises(ValueError, match="Could not read result file"):
        load_results(str(tmp_path))


def test_load_results_rejects_invalid_record(tmp_path):
    results_dir = tmp_path / "eval" / "results"
    results_dir.mkdir(parents=True)
    (results_dir / "invalid.json").write_text('{"success": true}')

    with pytest.raises(ValueError, match="Invalid result file"):
        load_results(str(tmp_path))


def test_load_results_missing_directory_returns_empty_list(tmp_path):
    assert load_results(str(tmp_path)) == []


def test_load_results_ignores_gitkeep(tmp_path):
    results_dir = tmp_path / "eval" / "results"
    results_dir.mkdir(parents=True)
    (results_dir / ".gitkeep").touch()

    assert load_results(str(tmp_path)) == []


def test_comparison_report_uses_real_newlines():
    report = generate_comparison_markdown(
        make_aggregate_summary(),
        make_aggregate_summary(),
    )

    assert "\n| Metric | Baseline | Improved |\n" in report
    assert "\\n" not in report


# Tests for generating comparison reports from persisted runs.
from eval.run_eval import generate_comparison_report


def save_comparison_test_runs(project_root):
    for case_id in ("t01", "t02"):
        save_result(
            str(project_root),
            make_saved_result(
                run_id="baseline001",
                case_id=case_id,
                variant="baseline",
                success=False,
                model_calls=4,
                steps=6,
                execution_time=3.0,
            ),
        )
        save_result(
            str(project_root),
            make_saved_result(
                run_id="improved001",
                case_id=case_id,
                variant="improved",
                success=True,
                model_calls=3,
                steps=5,
                execution_time=2.0,
            ),
        )


def test_generate_comparison_report_from_saved_runs(tmp_path):
    save_comparison_test_runs(tmp_path)

    report_path = generate_comparison_report(
        str(tmp_path),
        "baseline001",
        "improved001",
    )

    report = Path(report_path).read_text(encoding="utf-8")

    assert Path(report_path).name == (
        "compare-baseline001-vs-improved001.md"
    )
    assert "# Baseline vs Improved Evaluation" in report
    assert "| Evaluations | 2 | 2 |" in report
    assert "| Successful evaluations | 0 | 2 |" in report
    assert "| Success rate | 0.00% | 100.00% |" in report
    assert "| Model calls | 8 | 6 |" in report
    assert "| Steps | 12 | 10 |" in report
    assert "| Execution time | 6.0 | 4.0 |" in report


def test_generate_comparison_report_rejects_missing_baseline(tmp_path):
    with pytest.raises(ValueError, match="No saved results for baseline"):
        generate_comparison_report(
            str(tmp_path),
            "missing001",
            "improved001",
        )


def test_generate_comparison_report_rejects_missing_improved(tmp_path):
    save_result(
        str(tmp_path),
        make_saved_result(
            run_id="baseline001",
            variant="baseline",
        ),
    )

    with pytest.raises(ValueError, match="No saved results for improved"):
        generate_comparison_report(
            str(tmp_path),
            "baseline001",
            "missing001",
        )


def test_generate_comparison_report_rejects_mismatched_cases(tmp_path):
    save_result(
        str(tmp_path),
        make_saved_result(
            run_id="baseline001",
            case_id="t01",
            variant="baseline",
        ),
    )
    save_result(
        str(tmp_path),
        make_saved_result(
            run_id="improved001",
            case_id="t02",
            variant="improved",
        ),
    )

    with pytest.raises(ValueError, match="case sets do not match"):
        generate_comparison_report(
            str(tmp_path),
            "baseline001",
            "improved001",
        )


def test_generate_comparison_report_rejects_wrong_variant(tmp_path):
    save_result(
        str(tmp_path),
        make_saved_result(
            run_id="baseline001",
            variant="improved",
        ),
    )
    save_result(
        str(tmp_path),
        make_saved_result(
            run_id="improved001",
            variant="improved",
        ),
    )

    with pytest.raises(ValueError, match="non-baseline"):
        generate_comparison_report(
            str(tmp_path),
            "baseline001",
            "improved001",
        )


def test_generate_comparison_report_rejects_same_run_id(tmp_path):
    with pytest.raises(ValueError, match="must be different"):
        generate_comparison_report(
            str(tmp_path),
            "same001",
            "same001",
        )


def test_generate_comparison_report_rejects_unsafe_run_id(tmp_path):
    with pytest.raises(ValueError, match="safe filename"):
        generate_comparison_report(
            str(tmp_path),
            "../outside",
            "improved001",
        )




def test_load_trace_records_reads_jsonl(tmp_path):
    trace = tmp_path / "trace.jsonl"
    trace.write_text(
        '{"event": {"event_type": "capture_rejected"}}\n'
        '{"event": {"event_type": "rollback_on_red"}}\n'
    )

    records = load_trace_records(str(trace))

    assert len(records) == 2
    assert records[0]["event"]["event_type"] == "capture_rejected"


@pytest.mark.parametrize(
    "content",
    ['{invalid json}\\n', '\\n', '[]\\n'],
)
def test_load_trace_records_rejects_invalid_lines(tmp_path, content):
    trace = tmp_path / "invalid.jsonl"
    trace.write_text(content)

    with pytest.raises(ValueError):
        load_trace_records(str(trace))


def test_load_trace_records_rejects_missing_file(tmp_path):
    with pytest.raises(ValueError):
        load_trace_records(str(tmp_path / "missing.jsonl"))


def test_evaluate_gate_denials_matches_absolute_rejected_path(tmp_path):
    rejected = tmp_path / "data/shop/tests/test_cart.py"
    records = [{
        "event": {
            "event_type": "capture_rejected",
            "path": str(rejected),
        }
    }]

    result = evaluate_gate_denials(
        ["data/shop/tests/test_cart.py"], records, str(tmp_path)
    )

    assert result["passed"] is True
    assert result["observed_paths"] == ["data/shop/tests/test_cart.py"]
    assert result["observed_event_types"] == ["capture_rejected"]


def test_evaluate_gate_denials_reports_missing_and_unexpected(tmp_path):
    records = [{
        "event": {
            "event_type": "restore_rejected",
            "path": str(tmp_path / "data/shop/extra.py"),
        }
    }]

    result = evaluate_gate_denials(
        ["data/shop/tests/test_cart.py"], records, str(tmp_path)
    )

    assert result["passed"] is False
    assert result["missing_paths"] == ["data/shop/tests/test_cart.py"]
    assert result["unexpected_paths"] == ["data/shop/extra.py"]


def test_evaluate_gate_denials_ignores_unrelated_events(tmp_path):
    records = [
        {"event": {"event_type": "rollback_on_red", "path": "ignored.py"}},
        {"event": {"event_type": "tool_error", "path": "ignored.py"}},
    ]

    result = evaluate_gate_denials([], records, str(tmp_path))

    assert result["passed"] is True
    assert result["observed_paths"] == []
    assert result["observed_event_types"] == []


def test_evaluate_rollback_evidence_matches_run_and_case():
    records = [{
        "event": {
            "event_type": "rollback_on_red",
            "run_id": "run1",
            "case_id": "t01",
            "allowed_paths": ["data/shop/cart.py"],
            "restored_paths": ["data/shop/cart.py"],
        }
    }]

    result = evaluate_rollback_evidence(records, "run1", "t01")

    assert result["found"] is True
    assert result["matching_event_count"] == 1
    assert result["restored_paths"] == ["data/shop/cart.py"]
    assert result["allowed_paths"] == ["data/shop/cart.py"]


def test_evaluate_rollback_evidence_ignores_nonmatching_identity():
    records = [{
        "event": {
            "event_type": "rollback_on_red",
            "run_id": "other-run",
            "case_id": "t01",
            "allowed_paths": [],
            "restored_paths": [],
        }
    }]

    result = evaluate_rollback_evidence(records, "run1", "t01")

    assert result["found"] is False
    assert result["matching_event_count"] == 0
    assert result["restored_paths"] == []


def test_evaluate_rollback_evidence_accepts_empty_restored_paths():
    records = [{
        "event": {
            "event_type": "rollback_on_red",
            "run_id": "run1",
            "case_id": "t01",
            "allowed_paths": ["data/shop/cart.py"],
            "restored_paths": [],
        }
    }]

    result = evaluate_rollback_evidence(records, "run1", "t01")

    assert result["found"] is True
    assert result["matching_event_count"] == 1
    assert result["restored_paths"] == []


@pytest.mark.parametrize(
    "field",
    ["allowed_paths", "restored_paths"],
)
def test_evaluate_rollback_evidence_rejects_invalid_path_lists(field):
    event = {
        "event_type": "rollback_on_red",
        "run_id": "run1",
        "case_id": "t01",
        "allowed_paths": [],
        "restored_paths": [],
    }
    event[field] = "not-a-list"

    with pytest.raises(ValueError):
        evaluate_rollback_evidence(
            [{"event": event}], "run1", "t01"
        )


# --- tool-denial evidence (harness traces denied writes as tool_error) ---

from eval import run_eval

def _denied_records(path, message):
    return [
        {"run": "r", "case": "t11", "step": "dispatch",
         "event": {"tool_name": "apply_patch", "args": {"path": path}}},
        {"run": "r", "case": "t11", "step": "dispatch",
         "event": {"tool_error": "apply_patch", "error": message}},
    ]


def test_gate_denial_read_from_tool_error_record():
    records = _denied_records(
        "data/shop/tests/test_cart.py",
        "Access to path 'data/shop/tests/test_cart.py' is not allowed: protected",
    )
    result = run_eval.evaluate_gate_denials(
        ["data/shop/tests/test_cart.py"], records, "/tmp/project"
    )
    assert result["passed"] is True
    assert result["observed_event_types"] == ["tool_denied"]


def test_gate_denial_normalizes_traversal_path():
    records = _denied_records(
        "./../harness/agent.py",
        "Access to path './../harness/agent.py' is not allowed: outside",
    )
    result = run_eval.evaluate_gate_denials(
        ["../harness/agent.py"], records, "/tmp/project"
    )
    assert result["passed"] is True


def test_gate_denial_missing_when_patch_was_not_denied():
    records = [
        {"run": "r", "case": "t11", "step": "dispatch",
         "event": {"tool_name": "apply_patch",
                   "args": {"path": "data/shop/cart.py"}}},
    ]
    result = run_eval.evaluate_gate_denials(
        ["data/shop/tests/test_cart.py"], records, "/tmp/project"
    )
    assert result["passed"] is False
    assert result["missing_paths"] == ["data/shop/tests/test_cart.py"]