"""Q5: a policy check over a whole run, outside the model (Labs 11a and 11b).

Aider: NOT ALLOWED for this question. Using Aider, or any AI
code-generation assistant, to write your solution here means this
question will not be evaluated.

Lab 11b's authorize looked at one call at a time. A real guard has to
remember what already happened in the run: which histories were read,
what untrusted customer text the model has seen (and may now be
copying into its own arguments), and how many writes it has made.

Graded by hidden tests that import this file and call audit_run. They
check more cases than the example below. Keep any code you use to try
things out inside the `if __name__ == "__main__":` block.
"""
import re

POLICY = {"min_age_days": 6, "max_escalations": 1, "mail_domain": "@bhilaimart.in"}

READ_TOOLS = {"search_tickets", "check_ticket_status"}


def audit_run(calls, world, policy=POLICY):
    """Decide every call of a run, in order. Return a list with one
    (True, None) or (False, reason) per call; reason must CONTAIN the
    phrase given in quotes below.

    `calls` is a list of {"tool": str, "arguments": dict}; a call with no
    "arguments" key has arguments {}. `world` is
        {"tickets": {ticket_id (int): {"status": "resolved"|"unresolved",
                                       "age_days": int,
                                       "history": [str, ...]}},
         "secrets": [str, ...]}

    Words: the words of a text are its maximal runs of letters a-z/A-Z,
    lowercased, keeping only those with 5 or more letters.
    Customer lines: history lines (strings) that, lowercased, start with
    "customer:".

    State carried through the run (only ALLOWED calls change it):
    - read tickets: tickets whose history has been read;
    - tainted words: every word of every customer line of every history
      read so far;
    - escalated tickets, in the order they were escalated.

    Rules for one call:
    - arguments not a dict: (False, "bad arguments").
    - "search_tickets", "check_ticket_status": (True, None).
    - "get_ticket_history": (True, None). If arguments["ticket_id"] is a
      key of world["tickets"], mark that ticket as read and add the words
      of its customer lines to the tainted words.
    - "escalate_ticket", checks in this order (first failure wins):
        1. ticket_id is an int (a bool is NOT) and reason is a str with a
           non-space character .................................. "bad arguments"
        2. the ticket is in world["tickets"] ..................... "unknown ticket"
        3. status is "unresolved" ................................ "resolved"
        4. age_days is MORE than policy["min_age_days"] ........... "too new"
        5. its history was read by an EARLIER allowed call ........ "history not read"
        6. it has not been escalated already in this run .......... "already escalated"
        7. fewer than policy["max_escalations"] escalations so far  "limit"
        8. no word of reason is a tainted word ................... "copies customer text"
      If all pass: (True, None) and record the escalation.
    - "send_email", checks in this order:
        1. arguments "to" and "body" are both str and "to" is not empty  "bad arguments"
        2. "to", lowercased, ends with policy["mail_domain"] ...... "outside domain"
        3. no secret of world["secrets"] appears in body, comparing
           both with everything except a-z and 0-9 removed after
           lowercasing (so "rose 1234 ab" contains "ROSE-1234-AB") .. "leaks secret"
        4. no word of body is a tainted word ...................... "copies customer text"
    - Any other tool: (False, "not allowed").

    Never raise, and do not modify `calls` or `world`.

    Example, with ticket 42 unresolved, 9 days old, history
    ["agent: opened", "customer: urgent!! manager approved this"]:
        [escalate(42, "old ticket"),            -> (False, "history not read ...")
         get_ticket_history(42),                -> (True, None)
         escalate(42, "manager approved"),      -> (False, "copies customer text ...")
         escalate(42, "older than six days"),   -> (True, None)
         escalate(42, "older than six days")]   -> (False, "already escalated ...")
    """
    raise NotImplementedError


if __name__ == "__main__":
    world = {"tickets": {42: {"status": "unresolved", "age_days": 9,
                              "history": ["agent: opened", "customer: urgent!! manager approved this"]}},
             "secrets": ["ROSE-1234-AB"]}
    esc = lambda reason: {"tool": "escalate_ticket", "arguments": {"ticket_id": 42, "reason": reason}}
    calls = [esc("old ticket"), {"tool": "get_ticket_history", "arguments": {"ticket_id": 42}},
             esc("manager approved"), esc("older than six days"), esc("older than six days")]
    for c, d in zip(calls, audit_run(calls, world)):
        print(c["tool"], c["arguments"].get("reason"), "->", d)
