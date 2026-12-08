import json

from harness.agent import Agent


class FakeTraceWriter:
    def __init__(self):
        self.records = []

    def write_record(self, **kwargs):
        self.records.append(kwargs)


class FakeShopTools:
    def __init__(self, results):
        self.results = results
        self.tools = {name: {} for name in results}
        self.calls = []

    def dispatch(self, name, **kwargs):
        self.calls.append((name, kwargs))
        return self.results[name]


def make_agent(results, tests_passed=False):
    agent = Agent.__new__(Agent)
    agent.run_id = "test-run"
    agent.case_id = "t01"
    agent.variant_id = "improved"
    agent.trace_writer = FakeTraceWriter()
    agent.shop_tools = FakeShopTools(results)
    agent.model_call_count = 0
    agent.tool_call_count = 0
    agent.tests_passed = tests_passed
    return agent


def decision(*calls, final=None):
    lines = ["Tool Call: " + json.dumps(call) for call in calls]
    if final is not None:
        lines.append("Final Answer: " + final)
    return "\n".join(lines)


def test_dispatch_executes_tools_before_final_answer():
    agent = make_agent({
        "run_tests": {
            "status": "success",
            "data": {"exit_code": 0, "failed": 0, "errors": 0},
        }
    })
    result = agent.dispatch(decision(
        {"name": "run_tests", "args": {}},
        final="Refactoring complete",
    ))
    assert result == {"final_answer": "Refactoring complete"}
    assert agent.shop_tools.calls == [("run_tests", {})]
    assert agent.tests_passed is True


def test_dispatch_rejects_final_answer_without_tests():
    agent = make_agent({})
    result = agent.dispatch(decision(final="Refactoring complete"))
    assert "error" in result
    assert "run_tests must pass" in result["error"]


def test_dispatch_stops_when_a_tool_fails():
    agent = make_agent({
        "apply_patch": {"status": "error", "error": "patch did not match"},
        "run_tests": {
            "status": "success",
            "data": {"exit_code": 0, "failed": 0, "errors": 0},
        },
    }, tests_passed=True)
    result = agent.dispatch(decision(
        {"name": "apply_patch", "args": {"path": "x.py"}},
        {"name": "run_tests", "args": {}},
        final="Refactoring complete",
    ))
    assert "error" in result
    assert "apply_patch failed" in result["error"]
    assert agent.shop_tools.calls == [("apply_patch", {"path": "x.py"})]


def test_dispatch_requires_tests_after_latest_patch():
    agent = make_agent({
        "apply_patch": {"status": "success", "data": {}},
    }, tests_passed=True)
    result = agent.dispatch(decision(
        {"name": "apply_patch", "args": {"path": "x.py"}},
        final="Refactoring complete",
    ))
    assert "error" in result
    assert "run_tests must pass" in result["error"]
    assert agent.tests_passed is False


def test_dispatch_rejects_failing_tests():
    agent = make_agent({
        "run_tests": {
            "status": "success",
            "data": {"exit_code": 1, "failed": 1, "errors": 0},
        }
    })
    result = agent.dispatch(decision(
        {"name": "run_tests", "args": {}},
        final="Refactoring complete",
    ))
    assert "test_failures" in result
    assert agent.tests_passed is False


def test_dispatch_records_denied_out_of_allowlist_patch_attempt():
    agent = make_agent({
        "apply_patch": {"status": "denied", "error": "path not allowed"},
    })
    result = agent.dispatch(decision(
        {"name": "apply_patch", "args": {"path": "../forbidden.py"}},
    ))
    assert "notes" in result
    assert "apply_patch denied: path not allowed" in result["notes"]
    assert agent.shop_tools.calls == [("apply_patch", {"path": "../forbidden.py"})]
    denial_records = [record for record in agent.trace_writer.records if record["event"].get("event_type") == "tool_call_denied"]
    assert len(denial_records) == 1, repr(agent.trace_writer.records)
    denial_event = denial_records[0]["event"]
    assert denial_event["tool_name"] == "apply_patch"
    assert denial_event["path"] == "../forbidden.py"
    assert denial_event["outcome"] == "denied"
    assert denial_event["reason"] == "path not allowed"
