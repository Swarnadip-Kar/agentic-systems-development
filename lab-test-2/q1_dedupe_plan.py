"""Q1: remove repeated steps from a plan (Lab 8a).

Aider: NOT ALLOWED for this question. Using Aider, or any AI
code-generation assistant, to write your solution here means this
question will not be evaluated.

Planners often repeat themselves: the same read twice, or the same
write twice. A repeated write is dangerous (a ticket escalated twice);
a repeated read is wasteful, unless a write in between may have changed
what it would return.

Graded by hidden tests that import this file and call dedupe_plan.
They check more cases than the example below. Keep any code you use to
try things out inside the `if __name__ == "__main__":` block.
"""

PERMISSIONS = {
    "search_tickets": "read",
    "check_ticket_status": "read",
    "get_ticket_history": "read",
    "escalate_ticket": "write",
    "close_ticket": "write",
}

WRITES = {
    "escalate_ticket": "write",
    "close_ticket": "write",
}

READ_TIK = {
    "check_ticket_status": "read",
    "get_ticket_history": "read",
}


def dedupe_plan(plan):
    """Return a NEW list: `plan` with repeated steps removed, in order.

    `plan` is a list of steps {"tool": str, "arguments": dict}. Two steps
    are the SAME if their "tool" values are equal and their "arguments"
    dicts are equal (==). A step with no "arguments" key has arguments {}.

    Walk the steps in order and keep or drop each one:
    - A step whose tool is not in PERMISSIONS is dropped.
    - A write step is dropped if the same write was already KEPT earlier.
      Otherwise it is kept.
    - A read step is dropped if the same read was already kept earlier
      AND no write has been kept since then on the same ticket
      (arguments["ticket_id"] of the write == arguments["ticket_id"] of
      the read). A read with no ticket_id (e.g. search_tickets) is
      repeated-but-kept only if ANY write was kept since its earlier copy.
      Otherwise it is kept.
    - Do not modify `plan` or any of its steps.

    Example:
        [check(23), check(23), escalate(23), check(23), escalate(23)]
        -> [check(23), escalate(23), check(23)]
        (the second check is a repeat; the check after the write is kept
         because the write may have changed ticket 23; the second
         escalate is a repeated write)
    """



    new_plan = []
    new_plan2 = []
    written1 = dict()
    written2 = dict()
    write = False
    i = 0
    for step in plan:
      i+=1
      tool = step.get("tool")
      flag = False
      if tool not in PERMISSIONS:
        flag = True
        continue
      if tool in WRITES :
        for old_step in new_plan:
          if old_step == step :
            flag = True
            break
        if not flag :
          write = True
          arguments = step.get("arguments")
          id = step.get(arguments["ticket_id"])
          written1[id] = True
          written2[id] = True
      elif tool in READ_TIK :
        arguments = step.get("arguments")
        id = step.get(arguments["ticket_id"])
        if tool == "check_ticket_status" and not written1.get(id,True) :
          flag = True
          continue
        if tool == "get_ticket_history" and not written2.get(id,True) :
          flag = True
          continue
        if tool == "check_ticket_status" :
          written1[id] = False   
        if tool == "get_ticket_history" :
          written[id] = False 
      else :
        if write :
          write= False
        else :
          flag = True
      if not flag :
        new_plan.append(step)
        new_plan2.append(i)
      
    return new_plan


if __name__ == "__main__":
    check = {"tool": "check_ticket_status", "arguments": {"ticket_id": 23}}
    esc = {"tool": "escalate_ticket", "arguments": {"ticket_id": 23, "reason": "old"}}
    print(dedupe_plan([check, check, esc, check, esc]))
