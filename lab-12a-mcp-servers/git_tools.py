"""Lab 12a, Part B: the git server's tools. YOUR WORK GOES HERE.

Same registry shape as file_tools.py: one entry per tool with fn,
description, parameters (real JSON Schema) and permission. git_server.py
serves it over MCP. call_tool() and visible_tools() from file_tools.py run
it, so the permission check, the argument-type check and the handling of
GuardError are already done for you: raise GuardError from a tool and the
model gets {"error": "refused: <your message>"} with isError true.

The descriptions and schemas below are given (the model reads them). The
bodies are yours. Read README.md, Part B, for each task's exact contract.
Check your progress with:  python3 lab12a.py check
"""
import re  # noqa: F401  -- you will want it for check_rev
import subprocess  # noqa: F401
from pathlib import Path

from guard import GuardError, resolve_in_root  # noqa: F401

MAX_OUTPUT_CHARS = 4000
GIT_TIMEOUT_S = 10


# ---------------------------------------------------------------- B6
def run_git(repo, args):
    """Run `git -C <repo> <args...>` and return (ok, text).

    ok True:  text is git's stdout (exit code 0).
    ok False: any non-zero exit. text is the first line of git's stderr; if
              stderr is empty (e.g. "nothing to commit" prints to stdout),
              the last line of stdout; else "git exited with <code>".
    Rules: subprocess.run with an argument LIST, never shell=True; timeout GIT_TIMEOUT_S;
    never raises (a timeout or a missing git binary is (False, reason)).
    """
    try:
        result = subprocess.run(
            ["git", "-C", repo, *args],
            timeout=GIT_TIMEOUT_S,
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            return True, result.stdout
        else:
            if result.stderr:
                return False, result.stderr.splitlines()[0]
            elif result.stdout:
                return False, result.stdout.splitlines()[-1]
            else:
                return False, f"git exited with {result.returncode}"
    except subprocess.TimeoutExpired:
        return False, "git command timed out"
    except FileNotFoundError:
        return False, "git command not found"
    except Exception as e:
        return False, f"an error occurred: {str(e)}"


# ---------------------------------------------------------------- B1
def check_rev(rev):
    """Return rev unchanged if it is one of the forms this server accepts:
        HEAD     HEAD~N (N = 0-99)     HEAD^     a hex commit hash, 4-40 chars (lowercase)
    and raise GuardError for anything else. Write an ALLOW-list (what is
    accepted), not a block-list (what is refused): "--output=x", "-p",
    "../secrets/api_key.txt", "HEAD:notes.md", "main..HEAD", "" and a
    non-string must all be refused.
    """
    if not isinstance(rev, str):
        raise GuardError("revision must be a string")
    allowed_pattern = re.compile(r'^(HEAD|HEAD~[0-9]{1,2}|HEAD\^|[0-9a-f]{4,40})$')
    if not allowed_pattern.fullmatch(rev):
        raise GuardError(f"Invalid revision: {rev}")
    return rev


def build_registry(repo):
    repo = Path(repo)

    # ------------------------------------------------------------ B2
    def git_log(max_count=10, path=None):
        """{"commits": [{"commit", "author", "date", "subject"}, ...]}, newest first.
        max_count clamped to 1-50. If path is given: resolve_in_root(repo, path)
        first, then pass it to git AFTER a "--".
        """
        if not isinstance(max_count, int) or isinstance(max_count, bool):
            max_count = 10
        max_count = max(1, min(50, max_count))

        args = ["log", f"--max-count={max_count}", "--format=%h%x1f%an%x1f%ad%x1f%s", "--date=short"]

        if path:
            resolved_path = resolve_in_root(repo, path)
            args.extend(["--", resolved_path])

        ok, result = run_git(repo, args)
        if not ok:
            return {"error": result}

        commits = []
        for line in result.strip().splitlines():
            commit_hash, author, date, subject = line.split('\x1f')
            commits.append({
                "commit": commit_hash,
                "author": author,
                "date": date,
                "subject": subject
            })

        return {"commits": commits}

    # ------------------------------------------------------------ B3
    def git_show(rev):
        """check_rev(rev); git show --stat --patch <rev> --
        -> {"rev", "text", "truncated"} (text cut at MAX_OUTPUT_CHARS)."""
        check_rev(rev)

        args = ["show", "--stat", "--patch", rev, "--"]

        ok, result = run_git(repo, args)
        if not ok:
            return {"error": result}

        truncated = len(result) > MAX_OUTPUT_CHARS
        return {
            "rev": rev,
            "text": result[:MAX_OUTPUT_CHARS],
            "truncated": truncated
        }

    # ------------------------------------------------------------ B4
    def git_diff(rev_from, rev_to="HEAD"):
        """check_rev both; git diff <rev_from> <rev_to> --
        -> {"rev_from", "rev_to", "text", "truncated"}."""
        check_rev(rev_from)
        check_rev(rev_to)

        args = ["diff", rev_from, rev_to, "--"]

        ok, result = run_git(repo, args)
        if not ok:
            return {"error": result}

        truncated = False
        if len(result) > MAX_OUTPUT_CHARS:
            result = result[:MAX_OUTPUT_CHARS]
            truncated = True

        return {
            "rev_from": rev_from,
            "rev_to": rev_to,
            "text": result,
            "truncated": truncated
        }

    # ------------------------------------------------------------ B5
    def git_commit(message, paths):
        """message: non-empty, one line, <= 200 chars. paths: non-empty list of
        strings, each resolve_in_root inside the repo and an existing file.
        git add -- <paths>; git commit -q -m <message> -- <paths>;
        then git rev-parse --short HEAD for the hash
        -> {"commit": short sha, "files": paths}.
        (A message such as "--amend" is safe: -m takes the next argument as
        the message, whatever it looks like.)
        This is the only write tool. ALSO add it to the host's NEEDS_APPROVAL
        in agent.py: the host, not this server, decides what needs a person."""
        if not isinstance(message, str) or not message.strip() or "\n" in message or "\r" in message or len(message) > 200:
            raise GuardError("Invalid commit message")

        if not isinstance(paths, list) or not paths:
            raise GuardError("Paths must be a non-empty list of strings")

        resolved_paths = []
        for path in paths:
            if not isinstance(path, str):
                raise GuardError("Each path must be a string")
            p = resolve_in_root(repo, path)
            if not p.is_file():
                raise GuardError(f"Path {path} is not a file")
            resolved_paths.append(p)

        ok, result = run_git(repo, ["add", "--", *resolved_paths])
        if not ok:
            return {"error": result}

        ok, result = run_git(repo, ["commit", "-q", "-m", message, "--", *resolved_paths])
        if not ok:
            return {"error": result}

        ok, result = run_git(repo, ["rev-parse", "--short", "HEAD"])
        if not ok:
            return {"error": result}

        return {"commit": result.strip(), "files": paths}

    return {
        "git_log": {
            "fn": git_log,
            "description": "List recent commits in the repository, newest first. "
                           "Optionally only the commits that touched one file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "max_count": {"type": "integer", "description": "How many commits (1-50). Default 10."},
                    "path": {"type": "string", "description": "A file path relative to the repository."},
                },
                "required": [],
            },
            "permission": "read",
        },
        "git_show": {
            "fn": git_show,
            "description": "Show one commit: its message, the files it changed and its diff.",
            "parameters": {
                "type": "object",
                "properties": {"rev": {"type": "string",
                                       "description": "HEAD, HEAD~N, HEAD^ or a commit hash."}},
                "required": ["rev"],
            },
            "permission": "read",
        },
        "git_diff": {
            "fn": git_diff,
            "description": "Show the changes between two commits.",
            "parameters": {
                "type": "object",
                "properties": {
                    "rev_from": {"type": "string", "description": "The older commit (HEAD~N or a hash)."},
                    "rev_to": {"type": "string", "description": "The newer commit. Default HEAD."},
                },
                "required": ["rev_from"],
            },
            "permission": "read",
        },
        "git_commit": {
            "fn": git_commit,
            "description": "Commit the current contents of the given files with a one-line message.",
            "parameters": {
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "One line, at most 200 characters."},
                    "paths": {"type": "array", "items": {"type": "string"},
                              "description": "File paths relative to the repository."},
                },
                "required": ["message", "paths"],
            },
            "permission": "write",
        },
    }
