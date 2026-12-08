import subprocess

import pytest

from harness.agent import Agent


class FakeTraceWriter:
    def __init__(self):
        self.records = []

    def write_record(self, **kwargs):
        self.records.append(kwargs)


def git(repo, *args, check=True):
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=check,
    ).stdout.strip()


def make_repo(tmp_path):
    repo = str(tmp_path)
    git(repo, "init")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test User")

    (tmp_path / "first.py").write_text("original first\n")
    (tmp_path / "second.py").write_text("original second\n")

    git(repo, "add", ".")
    git(repo, "commit", "-m", "initial")
    return repo


def make_agent(repo, case_id="t01", allowed="first.py"):
    agent = Agent.__new__(Agent)
    agent.project_root = repo
    agent.case = {"files_allowed": [allowed]}
    agent.run_id = "shared-run"
    agent.case_id = case_id
    agent.variant_id = "improved"
    agent.trace_writer = FakeTraceWriter()

    # Provide offline dependencies
    agent.shop_tools = type(
        "FakeShopTools",
        (),
        {
            "tools": {"apply_patch": {}},
            "dispatch": lambda self, name, **kwargs: {
                "status": "success",
                "data": {}
            }
        }
    )()

    agent.rollback_manager = type(
        "FakeRollbackManager",
        (),
        {
            "restore_on_red": lambda self: None
        }
    )()

    agent.tool_call_count = 0
    agent.model_call_count = 0

    return agent


def test_cases_in_same_run_get_separate_branches(tmp_path):
    repo = make_repo(tmp_path)

    (tmp_path / "first.py").write_text("changed first\n")
    first = make_agent(repo, "t01", "first.py")
    first.commit_kept("shared-run", "t01")

    assert git(repo, "branch", "--show-current") == "runs/shared-run-t01"

    (tmp_path / "second.py").write_text("changed second\n")
    second = make_agent(repo, "t02", "second.py")
    second.commit_kept("shared-run", "t02")

    assert git(repo, "branch", "--show-current") == "runs/shared-run-t02"
    assert git(repo, "branch", "--list", "runs/shared-run-t01")
    assert git(repo, "branch", "--list", "runs/shared-run-t02")


def test_commit_failure_returns_to_original_branch(tmp_path):
    repo = make_repo(tmp_path)

    (tmp_path / "first.py").write_text("changed first\n")
    git(repo, "config", "user.name", "")

    original_branch = git(repo, "branch", "--show-current")
    agent = make_agent(repo)

    with pytest.raises(Exception, match="Failed to commit changes"):
        agent.commit_kept("shared-run", "t01")

    assert git(repo, "branch", "--show-current") == original_branch


def test_baseline_test_failures_do_not_commit_or_skip_rollback():
    agent = Agent.__new__(Agent)
    agent.run = lambda observation: {
        "status": "error",
        "commit_hash": None,
    }

    calls = []
    agent.rollback_manager = type(
        "Rollback",
        (),
        {"restore_on_red": lambda self: calls.append("rollback")},
    )()

    result = agent.baseline_variant("instruction", "source")

    assert result["status"] == "error"
    assert calls == ["rollback"]


def test_baseline_exception_triggers_rollback():
    agent = Agent.__new__(Agent)

    def fail_run(observation):
        raise RuntimeError("execution failed")

    agent.run = fail_run

    calls = []
    agent.rollback_manager = type(
        "Rollback",
        (),
        {"restore_on_red": lambda self: calls.append("rollback")},
    )()

    with pytest.raises(RuntimeError, match="execution failed"):
        agent.baseline_variant("instruction", "source")

    assert calls == ["rollback"]


def test_improved_exception_triggers_rollback():
    agent = Agent.__new__(Agent)

    def fail_run(instruction, source):
        raise RuntimeError("model execution failed")

    agent._improved_variant = fail_run

    calls = []
    agent.rollback_manager = type(
        "Rollback",
        (),
        {"restore_on_red": lambda self: calls.append("rollback")},
    )()

    with pytest.raises(RuntimeError, match="model execution failed"):
        agent.improved_variant("instruction", "source")

    assert calls == ["rollback"]


def test_terminal_failed_improved_run_triggers_single_rollback_and_trace_event(tmp_path):
    repo = make_repo(tmp_path)

    agent = make_agent(repo, "t08", "first.py")

    # Define a standalone rollback spy
    class RollbackSpy:
        def __init__(self, agent):
            self.agent = agent
            self.restore_on_red_calls = 0

        def restore_on_red(self):
            self.restore_on_red_calls += 1
            self.agent.on_event({
                "event_type": "rollback_on_red",
                "run_id": agent.run_id,
                "case_id": agent.case_id,
                "allowed_paths": agent.case["files_allowed"],
                "restored_paths": ["first.py"]
            })

    # Attach the standalone rollback spy
    agent.rollback_manager = RollbackSpy(agent)

    # Modify the allowlisted file
    (tmp_path / "first.py").write_text("changed first\n")

    def fail_run(instruction, source):
        raise RuntimeError("model execution failed")

    agent._improved_variant = fail_run

    with pytest.raises(RuntimeError, match="model execution failed"):
        agent.improved_variant("instruction", "source")

    assert agent.rollback_manager.restore_on_red_calls == 1
    assert len(agent.trace_writer.records) == 1
    assert agent.trace_writer.records[0]["event"]["event_type"] == "rollback_on_red"


def test_improved_variant_exhaustion_without_final_answer(tmp_path):
    repo = make_repo(tmp_path)

    agent = make_agent(repo, "t09", "first.py")

    # Stub the model response to never return a final answer
    decide_call_count = 0

    def stubbed_decide(observation):
        nonlocal decide_call_count
        decide_call_count += 1
        return "Tool Call: {\"name\": \"apply_patch\", \"args\": {\"path\": \"first.py\", \"old_text\": \"original first\\n\", \"new_text\": \"changed first\\n\"}}"

    agent.decide = stubbed_decide

    # Run the improved variant
    result = agent.improved_variant("instruction", "source")

    # Assert that the agent stops after 10 steps and reports exhaustion
    assert result["status"] == "exhausted"
    assert decide_call_count == 10
