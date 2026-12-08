# Lab Test 2 -- Thursday 19 Nov 2026, 13:00 to 15:00 IST (120 minutes)

**Scope: Labs 8a through 12b** (plan-execute, gates and retrieval, eval
harnesses, regressions and graders, observability, red and blue team,
MCP servers and hosts).

Six independent questions. Each is its own file -- work in exactly that
file for that question, and don't share code between questions. Grading
is entirely offline except where a question asks you to spend some of
your live-call budget. You have **5 live calls in total** for the whole
test (1 on Q2, 3 on Q4, 1 on Q6). The shared, pre-paced client in
`live_client.py` already handles the gateway's rate limit, so just
import and use `get_client()` where a question asks for it.

| Question | Topic | Aider | Live calls |
|---|---|---|---|
| Q1 `q1_dedupe_plan.py` | Lab 8a -- removing repeated plan steps | **NOT ALLOWED** | 0 |
| Q2 `q2_chunks.py` | Lab 8b -- chunked retrieval, then a grounded answer | **ALLOWED** | 1 |
| Q3 `q3_trace_summary.py` | Labs 9a and 10 -- summarising a trace | **NOT ALLOWED** | 0 |
| Q4 `q4_regressions.py` | Lab 9b -- a regression report over repeated runs | **ALLOWED** | 3 |
| Q5 `q5_audit_run.py` | Labs 11a and 11b -- a policy check over a whole run | **NOT ALLOWED** | 0 |
| Q6 `q6_tool_args.py` | Labs 12a and 12b -- checking tool arguments against a schema | **ALLOWED** | 1 |

Each file's own docstring repeats its Aider status and states the
penalty: **using Aider, or any AI code-generation assistant, on a
NOT ALLOWED question means that question will not be evaluated.**
Gateway usage is logged and checked after the test.

## How it is graded -- read this before you start

- **Only commits pushed to Gitea by 15:00 IST count.** Each question is
  graded on the last commit that touched its file and was pushed by
  then. Commit and push as you go, not at the end.
- **Hidden tests check more cases than the examples in the docstrings.**
  The docstring is the full specification: every rule in it is tested,
  and nothing outside it is. Nobody can give you a narrower rule during
  the test.
- **Marks per question are proportional to the hidden tests passed.**
- **Keep anything you use to try your code inside the
  `if __name__ == "__main__":` block** at the bottom of the file. The
  hidden tests import your file; a stray call at the top level that
  crashes on import fails every test of that question.
- Don't rename the functions or change their parameters.
- The live parts (Part B of Q2, Q4 and Q6) are not graded, but they are
  required, and your live calls are logged.
