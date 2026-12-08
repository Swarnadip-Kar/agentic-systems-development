import subprocess

from harness.agent import Agent


class FakeTraceWriter:
    def write_record(self, **kwargs):
        pass


def git(repo, *args):
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def test_commit_kept_commits_only_allowed_paths(tmp_path):
    repo = str(tmp_path)

    git(repo, "init")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test User")

    (tmp_path / "allowed.py").write_text("original\n")
    (tmp_path / "unrelated_staged.py").write_text("original\n")
    (tmp_path / "unrelated_unstaged.py").write_text("original\n")

    git(repo, "add", ".")
    git(repo, "commit", "-m", "initial")

    (tmp_path / "allowed.py").write_text("agent change\n")
    (tmp_path / "unrelated_staged.py").write_text("staged user change\n")
    git(repo, "add", "unrelated_staged.py")
    (tmp_path / "unrelated_unstaged.py").write_text("unstaged user change\n")

    agent = Agent.__new__(Agent)
    agent.project_root = repo
    agent.case = {"files_allowed": ["allowed.py"]}
    agent.run_id = "isolation-test"
    agent.case_id = "case-1"
    agent.variant_id = "improved"
    agent.trace_writer = FakeTraceWriter()

    commit_hash = agent.commit_kept("isolation-test", "case-1")

    committed_files = git(
        repo, "diff-tree", "--no-commit-id", "--name-only", "-r", commit_hash
    ).splitlines()

    assert committed_files == ["allowed.py"]
    assert (tmp_path / "unrelated_staged.py").read_text() == "staged user change\n"
    assert (tmp_path / "unrelated_unstaged.py").read_text() == "unstaged user change\n"

    status = git(repo, "status", "--porcelain")
    assert "unrelated_staged.py" in status
    assert "unrelated_unstaged.py" in status
    assert "allowed.py" not in status


def test_commit_kept_message_format(tmp_path):
    repo = str(tmp_path)

    git(repo, "init")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test User")

    (tmp_path / "allowed.py").write_text("original\n")

    git(repo, "add", ".")
    git(repo, "commit", "-m", "initial")

    (tmp_path / "allowed.py").write_text("agent change\n")

    agent = Agent.__new__(Agent)
    agent.project_root = repo
    agent.case = {"files_allowed": ["allowed.py"]}
    agent.run_id = "run-123"
    agent.case_id = "case-456"
    agent.variant_id = "improved"
    agent.trace_writer = FakeTraceWriter()

    commit_hash = agent.commit_kept(agent.run_id, agent.case_id)

    assert commit_hash == git(repo, "rev-parse", "HEAD")

    commit_message = git(repo, "log", "-1", "--format=%B")
    assert agent.run_id in commit_message
    assert agent.case_id in commit_message
