import json
import subprocess
from pathlib import Path

from harness import run_case as run_case_module


def git(repo, *args):
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def prepare_project(tmp_path):
    repo = tmp_path
    shop = repo / "data" / "shop"
    cases = repo / "eval" / "cases"
    shop.mkdir(parents=True)
    cases.mkdir(parents=True)

    (shop / "cart.py").write_text("def cart_total():\n    return 10\n")
    (repo / "unrelated.txt").write_text("original\n")

    git(repo, "init")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test User")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "initial")

    case = {
        "case_id": "t01",
        "instruction": "Rename total.",
        "target_file": "data/shop/cart.py",
        "files_allowed": ["data/shop/cart.py"],
    }
    case_path = cases / "t01.json"
    case_path.write_text(json.dumps(case))

    return repo, case_path


def test_run_case_rejects_preexisting_allowed_file_changes(tmp_path, monkeypatch):
    repo, case_path = prepare_project(tmp_path)
    monkeypatch.chdir(repo)

    target = repo / "data" / "shop" / "cart.py"
    target.write_text(target.read_text() + "# user change\n")

    def unexpected_agent(*args, **kwargs):
        raise AssertionError("Agent must not initialize for a dirty case file")

    monkeypatch.setattr(run_case_module, "Agent", unexpected_agent)

    result = run_case_module.run_case(str(case_path), "improved", "test-run")

    assert "error" in result
    assert "pre-existing local changes" in result["error"]


def test_run_case_allows_unrelated_local_changes(tmp_path, monkeypatch):
    repo, case_path = prepare_project(tmp_path)
    monkeypatch.chdir(repo)

    (repo / "unrelated.txt").write_text("user change\n")

    class FakeAgent:
        def __init__(self, *args, **kwargs):
            pass

        def improved_variant(self, instruction, source_context):
            assert "def cart_total" in source_context
            return {
                "status": "done",
                "elapsed_time": 0,
                "model_call_count": 0,
                "tool_call_count": 0,
                "commit_hash": None,
            }

    monkeypatch.setattr(run_case_module, "Agent", FakeAgent)

    result = run_case_module.run_case(str(case_path), "improved", "test-run")

    assert result["status"] == "done"
    assert (repo / "unrelated.txt").read_text() == "user change\n"
