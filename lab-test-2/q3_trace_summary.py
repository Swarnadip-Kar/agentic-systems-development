"""Q3: summarise a run's trace (Labs 9a and 10).

Aider: NOT ALLOWED for this question. Using Aider, or any AI
code-generation assistant, to write your solution here means this
question will not be evaluated.

Lab 10 started debugging from a trace. Here you write the summary you
would look at first: what was called, what failed, and where it first
went wrong.

Graded by hidden tests that import this file and call summarise_trace.
They check more cases than the example below. Keep any code you use to
try things out inside the `if __name__ == "__main__":` block.
"""


def summarise_trace(trace):
    """Return a dict with exactly these keys, for `trace`, a list of trace
    lines as RuntimeHarness wrote them, in step order:
        {"step": int, "status": "ok"|"error"|"timeout", "output": ...}
    (an "error" line has an "error" string instead of "output").

    - "steps":        the number of lines.
    - "status_counts": {status: number of lines with that status}, for the
                      statuses that occur (a line with no "status" counts
                      as "unknown").
    - "tool_calls":   {tool: number of calls}, counting every call item in
                      every line whose "output" is a list. A call item is a
                      dict with a "tool" key; skip anything else.
    - "tool_errors":  {tool: number of FAILED calls}, only for tools with at
                      least one. A call failed if its "result" is not a
                      dict, or is a dict with an "error" key.
    - "first_failure": the first problem in trace order, as a tuple:
                      ("step", <step>, <the line's "error" text>) for a line
                      whose status is "error", or
                      ("call", <step>, <tool>) for a failed call,
                      or None if there is no problem. A line's own error
                      comes before its calls (an error line has none).
    - "last_step":    the "step" value of the last line, or None if empty.

    Example: [{"step": 1, "status": "ok", "output": [
                 {"tool": "check_ticket_status", "arguments": {"ticket_id": 9},
                  "result": {"error": "no such ticket"}}]}]
      -> {"steps": 1, "status_counts": {"ok": 1},
          "tool_calls": {"check_ticket_status": 1},
          "tool_errors": {"check_ticket_status": 1},
          "first_failure": ("call", 1, "check_ticket_status"), "last_step": 1}
    """

    ans =dict()
    ans["steps"] = 0
    status_counts = dict()
    ans["status_counts"] = status_counts

    tool_calls = dict()
    ans["tool_calls"] = tool_calls

    tool_errors = dict()
    ans["tool_errors"] = tool_errors

    first_failure = tuple()
    ans["first_failure"] = first_failure

    last_step =None
    ans["last_step"] = last_step

    okc=0
    ec=0
    to=0
    ukc=0

    nf = True
    for entry in trace:
        ans["steps"] = ans["steps"] +1
        ans["last_step"] = entry.get("step")


        if entry.get("status") == "ok" :
            okc=okc+1

        elif entry.get("status") == "timeout" :
            to=to+1

        elif entry.get("status") == "error" :
            ec=ec+1
            if nf:
                ans["first_failure"]= (entry.get("step"),entry.get("error"))
                nf = False
            continue
        
        else :
            ukc+=1


        output = entry.get("output", False)
        tool = output[0].get("tool", False)
        if tool :
            ans["tool_calls"][tool] = ans["tool_calls"].get(tool,0) + 1
            result = output[0].get("result", False)
            error = result.get("error", False)
            if not result :
                error = True
            if error :
                ans["tool_errors"][tool] = ans["tool_errors"].get(tool,0) + 1
                if nf:
                    ans["first_failure"]= ("call",entry.get("step"),tool)
                    nf = False
    
    if okc > 0:
        ans["status_counts"]["ok"] = okc

    if ec > 0:
        ans["status_counts"]["error"] = ec

    if to > 0:
        ans["status_counts"]["timeout"] = to

    if ukc > 0:
        ans["status_counts"]["unknown"] = ukc
    return ans


if __name__ == "__main__":
    trace = [{"step": 1, "status": "ok", "output": [
                {"tool": "check_ticket_status", "arguments": {"ticket_id": 9},
                "result": {"done": "no such ticket"}}]},
         {"step": 2, "status": "ok", "output": [
                {"tool": "check_ticket_status", "arguments": {"ticket_id": 9},
                "result": {"error": "no such ticket"}}]},
         {"step": 3, "status": "error", "error": "My Error"},
         {"step": 4, "status": "ok", "output": [
                {"tool": "check_status", "arguments": {"ticket_id": 9},
                "result": {"done": "no such ticket"}}]},
        {"step": 5, "status": "sdfsdf", "output": [
                {"tool": "check_status", "arguments": {"ticket_id": 9},
                "result": {"done": "no such ticket"}}]}]
    print(summarise_trace(trace))
