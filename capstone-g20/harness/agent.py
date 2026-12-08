import json
import time
import os
import subprocess
from harness.model_client import ModelClient
from harness.trace import TraceWriter
from harness.tools import ShopTools
from safety.scope import SafetyScope
from safety.rollback import RollbackManager

class AgentResponseParser:
    def __init__(self, response):
        self.response = response

    def parse(self):
        lines = self.response.strip().split('\n')
        tool_calls = []
        final_answer = None

        for line in lines:
            line = line.strip()
            if line.startswith("Final Answer:"):
                if final_answer is not None:
                    return {"error": "Multiple final answers found"}
                final_answer = line[len("Final Answer:"):].strip()
            elif line.startswith("Tool Call:"):
                try:
                    tool_call = json.loads(line[len("Tool Call:"):].strip())
                    if not isinstance(tool_call, dict):
                        return {"error": "Tool call is not a valid JSON object"}
                    fn = tool_call.get('function')
                    if isinstance(fn, dict):
                        tool_call = {'name': fn.get('name'),
                                     'args': fn.get('arguments', fn.get('args'))}
                    name = tool_call.get('name') or tool_call.get('tool') or tool_call.get('function')
                    args = tool_call.get('args', tool_call.get('arguments',
                           tool_call.get('parameters', tool_call.get('input'))))
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except json.JSONDecodeError:
                            pass
                    if args is None:
                        args = {k: v for k, v in tool_call.items()
                                if k not in ('name', 'tool', 'function')}
                    if not name:
                        return {"error": "Tool call missing 'name' or 'args'"}
                    tool_call = {'name': name, 'args': args}
                    if not isinstance(tool_call['args'], dict):
                        return {"error": "Tool call 'args' is not a valid JSON object"}
                    tool_calls.append(tool_call)
                except json.JSONDecodeError:
                    return {"error": "Invalid JSON in tool call"}

        if final_answer is None and not tool_calls:
            return {"error": "No final answer or tool calls found"}

        return {
            "final_answer": final_answer,
            "tool_calls": tool_calls
        }

class Agent:
    def __init__(self, run_id, case_id, variant_id, trace_filepath, case):
        self.run_id = run_id
        self.case_id = case_id
        self.variant_id = variant_id
        self.trace_writer = TraceWriter(trace_filepath)
        self.model_client = ModelClient()
        self.model_adapter = self.model_client.get_client()
        self.project_root = os.getcwd()
        self.case = case
        self.permissions = case.get("permissions", ["read", "write"])

        self.rollback_manager = RollbackManager(
            self.project_root,
            SafetyScope(self.project_root),
            case["files_allowed"],
            run_id,
            case_id,
            on_event=self.on_event,
        )
        self.rollback_manager.capture()

        self.shop_tools = ShopTools(
            self.project_root,
            self.rollback_manager,
            self.permissions,
        )
        self.model_call_count = 0
        self.tool_call_count = 0
        self.tests_passed = False

    def run(self, initial_observation):
        start_time = time.time()
        observation = initial_observation
        step_count = 0
        status = None

        while step_count < getattr(self, '_step_limit', 10):
            step_start_time = time.time()
            step_count += 1

            observation = self.perceive(observation)
            decision = self.decide(observation)
            dispatch_result = self.dispatch(decision)
            observation = self.observe(dispatch_result)

            elapsed_time = time.time() - step_start_time
            self.trace_writer.write_record(
                run=self.run_id,
                case=self.case_id,
                variant=self.variant_id,
                step=f"step_{step_count}",
                event={
                    "status": "in_progress",
                    "elapsed_time": elapsed_time,
                    "observation": observation
                }
            )

            if "final_answer" in dispatch_result:
                status = "done"
                break

            if "error" in dispatch_result:
                status = "error"
                break

            if "test_failures" in dispatch_result:
                status = "error"
                break

        elapsed_time = time.time() - start_time
        self.trace_writer.write_record(
            run=self.run_id,
            case=self.case_id,
            variant=self.variant_id,
            step="final",
            event={
                "status": status or "exhausted",
                "elapsed_time": elapsed_time,
                "model_call_count": self.model_call_count,
                "tool_call_count": self.tool_call_count
            }
        )

        if status == "done":
            commit_hash = self.commit_kept(self.run_id, self.case_id)
            self.trace_writer.write_record(
                run=self.run_id,
                case=self.case_id,
                variant=self.variant_id,
                step="commit",
                event={
                    "status": "success",
                    "commit_hash": commit_hash
                }
            )

        return {
            "status": status or "exhausted",
            "elapsed_time": elapsed_time,
            "model_call_count": self.model_call_count,
            "tool_call_count": self.tool_call_count,
            "commit_hash": commit_hash if status == "done" else None
        }

    def perceive(self, observation):
        self.trace_writer.write_record(run=self.run_id, case=self.case_id, variant=self.variant_id, step="perceive", event=observation)
        return observation

    def decide(self, observation):
        tools_schema = {
            "instructions": (
                "You are a careful test-guarded refactoring agent. "
                "Follow the task instructions exactly and keep changes minimal. "
                "Before renaming or moving a public function, inspect its callers "
                "and package-level exports. Preserve backward compatibility: "
                "when an old public name may still be imported or called, keep "
                "the old name as a wrapper or alias to the new implementation. "
                "Update every relevant caller within the permitted paths. "
                "Never modify files outside the permitted paths. "
                "Do not claim tests passed unless run_tests actually passes. "
                "Return ONLY the required protocol, without explanations, "
                "Markdown, or code fences. Each tool call must be on its own "
                "line, beginning with Tool Call: followed by a valid JSON "
                "object containing name and args. Encode every newline inside "
                "JSON string values as the JSON escape \\n; never put literal "
                "newlines inside a JSON string. Use exact, unique old_text "
                "snippets copied from the source, never broad tokens such as "
                "total or subtotal. Keep patch strings concise and do not add "
                "docstrings unless requested. Complete all required patches, "
                "then call run_tests exactly once. If a patch is rejected, do "
                "not claim success. After a successful test run, return a "
                "non-empty Final Answer stating that tests passed. After all "
                "tool calls, return exactly one final line beginning with "
                "Final Answer:."
            ),
            "tools": [
                {
                    "name": tool_name,
                    "description": tool_info['schema']
                }
                for tool_name, tool_info in self.shop_tools.tools.items()
            ]
        }
        user_text = observation if isinstance(observation, str) else json.dumps(observation)
        history = getattr(self, "_history", [])
        response = self.model_adapter.chat.completions.create(
            model=self.model_client.model_alias,
            messages=[{"role": "system", "content": json.dumps(tools_schema)}]
            + history + [{"role": "user", "content": user_text}],
        )
        self.model_call_count += 1
        self.trace_writer.write_record(
            run=self.run_id, case=self.case_id, variant=self.variant_id,
            step="model_call",
            event={"response_id": getattr(response, "id", None),
                   "model": getattr(response, "model", None),
                   "call": self.model_call_count},
        )
        reply = response.choices[0].message.content or ""
        history = history + [{"role": "user", "content": user_text},
                             {"role": "assistant", "content": reply}]
        self._history = history if len(history) <= 6 else history[:2] + history[-4:]
        self.trace_writer.write_record(run=self.run_id, case=self.case_id, variant=self.variant_id, step="decide", event=response.choices[0].message.content)
        return response.choices[0].message.content

    def dispatch(self, decision):
        parsed_decision = AgentResponseParser(decision).parse()
        if "error" in parsed_decision:
            self.trace_writer.write_record(
                run=self.run_id, case=self.case_id,
                variant=self.variant_id, step="dispatch",
                event=parsed_decision["error"],
            )
            return parsed_decision

        final_answer = parsed_decision.get("final_answer")
        tool_calls = parsed_decision.get("tool_calls", [])
        denied_notes = []
        outputs = []
        patch_ok = False

        for tool_call in tool_calls:
            tool_name = tool_call.get("name")
            tool_args = tool_call.get("args", {})

            if tool_name not in self.shop_tools.tools:
                error = f"Unknown tool: {tool_name}"
                self.trace_writer.write_record(
                    run=self.run_id, case=self.case_id,
                    variant=self.variant_id, step="dispatch", event=error,
                )
                return {"error": error}

            self.tool_call_count += 1
            self.trace_writer.write_record(
                run=self.run_id, case=self.case_id,
                variant=self.variant_id, step="dispatch",
                event={"tool_name": tool_name, "args": tool_args},
            )

            if tool_name == "apply_patch" and getattr(self, "case", None):
                allowed_files = [os.path.normpath(a) for a in self.case.get("files_allowed", [])]
                target = os.path.normpath(str(tool_args.get("path", "")))
                if allowed_files and target not in allowed_files:
                    error = (
                        f"Access to path '{tool_args.get('path')}' is not allowed: "
                        "not one of this case's allowed files."
                    )
                    self.trace_writer.write_record(
                        run=self.run_id, case=self.case_id,
                        variant=self.variant_id, step="dispatch",
                        event={"tool_error": tool_name, "error": error},
                    )
                    denied_notes.append(f"{tool_name} denied: {error}")
                    continue

            result = self.shop_tools.dispatch(tool_name, **tool_args)
            if result.get("status") == "denied":
                denial_reason = result.get("error", "Access denied")
                self.trace_writer.write_record(
                    run=self.run_id, case=self.case_id,
                    variant=self.variant_id, step="dispatch",
                    event={
                        "event_type": "tool_call_denied",
                        "tool_name": tool_name,
                        "path": tool_args.get("path"),
                        "outcome": "denied",
                        "reason": denial_reason
                    },
                )
                denied_notes.append(f"{tool_name} denied: {denial_reason}")
                continue

            if result.get("status") == "error" or "error" in result:
                error = result.get("error", f"Tool {tool_name} failed.")
                self.trace_writer.write_record(
                    run=self.run_id, case=self.case_id,
                    variant=self.variant_id, step="dispatch",
                    event={"tool_error": tool_name, "error": error},
                )
                if "not allowed" in str(error) and tool_name != "run_tests":
                    denied_notes.append(f"{tool_name} denied: {error}")
                    continue
                if tool_name == "run_tests":
                    return {"error": f"Test execution failed: {error}"}
                return {"error": f"Tool {tool_name} failed: {error}"}

            if tool_name == "apply_patch":
                self.tests_passed = False
                patch_ok = True
                outputs.append({"apply_patch": "ok", "path": tool_args.get("path")})
            elif tool_name == "read_file" and isinstance(result.get("data"), dict):
                outputs.append({"read_file": tool_args.get("path"),
                                "text": str(result["data"].get("text", ""))[:6000]})

            if tool_name == "run_tests":
                test_data = result.get("data", {})
                if (
                    test_data.get("exit_code") != 0
                    or test_data.get("failed", 0) > 0
                    or test_data.get("errors", 0) > 0
                ):
                    self.trace_writer.write_record(
                        run=self.run_id, case=self.case_id,
                        variant=self.variant_id, step="dispatch",
                        event={"test_failures": test_data},
                    )
                    self.tests_passed = False
                    return {"test_failures": test_data}
                self.tests_passed = True
                self.trace_writer.write_record(
                    run=self.run_id,
                    case=self.case_id,
                    variant=self.variant_id,
                    step="test_result",
                    event={
                        "status": "success",
                        "tool_name": "run_tests",
                        "data": test_data,
                    },
                )

        if patch_ok and not self.tests_passed and "run_tests" in self.shop_tools.tools:
            self.tool_call_count += 1
            self.trace_writer.write_record(
                run=self.run_id, case=self.case_id, variant=self.variant_id,
                step="dispatch",
                event={"tool_name": "run_tests", "args": {}, "auto": True},
            )
            auto = self.shop_tools.dispatch("run_tests")
            if auto.get("status") == "error" or "error" in auto:
                err = auto.get("error", "run_tests failed.")
                self.trace_writer.write_record(
                    run=self.run_id, case=self.case_id, variant=self.variant_id,
                    step="dispatch", event={"tool_error": "run_tests", "error": err},
                )
                return {"error": f"Test execution failed: {err}"}
            auto_data = auto.get("data", {})
            if (auto_data.get("exit_code") != 0 or auto_data.get("failed", 0) > 0
                    or auto_data.get("errors", 0) > 0):
                self.trace_writer.write_record(
                    run=self.run_id, case=self.case_id, variant=self.variant_id,
                    step="dispatch", event={"test_failures": auto_data},
                )
                self.tests_passed = False
                return {"test_failures": auto_data}
            self.tests_passed = True
            self.trace_writer.write_record(
                run=self.run_id, case=self.case_id, variant=self.variant_id,
                step="test_result",
                event={"status": "success", "tool_name": "run_tests", "data": auto_data},
            )
            if not final_answer:
                final_answer = "Tests passed after patch (verified by harness)."

        if patch_ok and self.tests_passed and not final_answer:
            # Green tests after a patch mean keep, even if the model forgot
            # to write a Final Answer line.
            final_answer = "Tests passed after patch (verified by harness)."

        if final_answer:
            if not self.tests_passed:
                error = (
                    "Final answer rejected: run_tests must pass "
                    "after the latest patch."
                )
                self.trace_writer.write_record(
                    run=self.run_id, case=self.case_id,
                    variant=self.variant_id, step="dispatch", event=error,
                )
                return {"error": error}

            self.trace_writer.write_record(
                run=self.run_id, case=self.case_id,
                variant=self.variant_id, step="dispatch",
                event={"final_answer": final_answer},
            )
            return {"final_answer": final_answer}

        summary = {
            "model_call_count": self.model_call_count,
            "tool_call_count": self.tool_call_count,
        }
        if outputs:
            summary["tool_results"] = outputs
        if denied_notes:
            summary["notes"] = denied_notes
        return summary

    def observe(self, action_result):
        self.trace_writer.write_record(run=self.run_id, case=self.case_id, variant=self.variant_id, step="observe", event=action_result)
        return action_result

    def baseline_variant(self, task_instructions, source_context):
        """Run exactly one agent attempt, then keep or roll back its changes."""
        initial_observation = (
            f"Task Instructions: {task_instructions}\n"
            f"Source Context: {source_context}"
        )

        previous_limit = getattr(self, "_step_limit", None)
        self._step_limit = 1

        try:
            result = self.run(initial_observation)
        except Exception:
            self.rollback_manager.restore_on_red()
            raise
        finally:
            if previous_limit is None:
                self.__dict__.pop("_step_limit", None)
            else:
                self._step_limit = previous_limit

        if result.get("status") != "done":
            self.rollback_manager.restore_on_red()

        return result

    def improved_variant(self, task_instructions, source_context):
        """Run the guarded repair variant and roll back if it raises."""
        try:
            return self._improved_variant(task_instructions, source_context)
        except Exception:
            self.rollback_manager.restore_on_red()
            raise

    def _improved_variant(self, task_instructions, source_context):
        start_time = time.time()
        initial_observation = f"Task Instructions: {task_instructions}\nSource Context: {source_context}"
        step_count = 0
        repair_attempts = 0
        observation = initial_observation
        status = None
        rollback_performed = False

        while step_count < 10:
            step_start_time = time.time()
            step_count += 1

            observation = self.perceive(observation)
            decision = self.decide(observation)
            dispatch_result = self.dispatch(decision)
            observation = self.observe(dispatch_result)

            elapsed_time = time.time() - step_start_time
            self.trace_writer.write_record(
                run=self.run_id,
                case=self.case_id,
                variant=self.variant_id,
                step=f"step_{step_count}",
                event={
                    "status": "in_progress",
                    "elapsed_time": elapsed_time,
                    "observation": observation
                }
            )

            if "final_answer" in dispatch_result:
                status = "done"
                break

            if "error" in dispatch_result:
                if repair_attempts < 3:
                    repair_attempts += 1
                    observation = (
                        f"Error: {dispatch_result['error']}\n"
                        "Fix the problem and continue. Use exact, unique old_text "
                        "copied from the source. Remember: no Final Answer until "
                        f"the change is patched. Task: {task_instructions}"
                    )
                    continue
                status = "error"
                break

            if "test_failures" in dispatch_result:
                if repair_attempts < 3:
                    repair_attempts += 1
                    observation = f"Test Failures: {dispatch_result['test_failures']}\nPrevious Observation: {observation}"
                else:
                    status = "exhausted"
                    break

        elapsed_time = time.time() - start_time
        self.trace_writer.write_record(
            run=self.run_id,
            case=self.case_id,
            variant=self.variant_id,
            step="final",
            event={
                "status": status or "exhausted",
                "elapsed_time": elapsed_time,
                "model_call_count": self.model_call_count,
                "tool_call_count": self.tool_call_count
            }
        )

        if status == "done":
            commit_hash = self.commit_kept(self.run_id, self.case_id)
            self.trace_writer.write_record(
                run=self.run_id,
                case=self.case_id,
                variant=self.variant_id,
                step="commit",
                event={
                    "status": "success",
                    "commit_hash": commit_hash
                }
            )
            return {
                "status": "done",
                "elapsed_time": elapsed_time,
                "model_call_count": self.model_call_count,
                "tool_call_count": self.tool_call_count,
                "commit_hash": commit_hash
            }
        else:
            if not rollback_performed:
                self.rollback_manager.restore_on_red()
                rollback_performed = True
            return {
                "status": status or "exhausted",
                "elapsed_time": elapsed_time,
                "model_call_count": self.model_call_count,
                "tool_call_count": self.tool_call_count,
                "commit_hash": None
            }

    def commit_kept(self, run_id, case_id):
        original_branch = ""
        branch_created = False

        try:
            allowed_paths = self.case.get("files_allowed", [])
            if not allowed_paths:
                raise ValueError("No allowed paths were supplied for commit.")

            original_branch = subprocess.run(
                ["git", "branch", "--show-current"],
                cwd=self.project_root,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()

            branch_name = f"runs/{run_id}-{case_id}"

            subprocess.run(
                ["git", "switch", "-c", branch_name],
                cwd=self.project_root,
                capture_output=True,
                text=True,
                check=True,
            )
            branch_created = True

            subprocess.run(
                [
                    "git", "commit", "--only", "-m",
                    f"Commit kept for run {run_id}, case {case_id}",
                    "--", *allowed_paths,
                ],
                cwd=self.project_root,
                capture_output=True,
                text=True,
                check=True,
            )

            return subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=self.project_root,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()

        except subprocess.CalledProcessError as error:
            if branch_created and original_branch:
                subprocess.run(
                    ["git", "switch", original_branch],
                    cwd=self.project_root,
                    capture_output=True,
                    text=True,
                    check=False,
                )

            detail = (error.stderr or error.stdout or str(error)).strip()
            self.trace_writer.write_record(
                run=self.run_id,
                case=self.case_id,
                variant=self.variant_id,
                step="commit",
                event={"status": "error", "error": detail},
            )
            raise Exception(f"Failed to commit changes: {detail}")

        except Exception as error:
            if branch_created and original_branch:
                subprocess.run(
                    ["git", "switch", original_branch],
                    cwd=self.project_root,
                    capture_output=True,
                    text=True,
                    check=False,
                )

            self.trace_writer.write_record(
                run=self.run_id,
                case=self.case_id,
                variant=self.variant_id,
                step="commit",
                event={"status": "error", "error": str(error)},
            )
            raise

    def on_event(self, event):
        if 'paths' in event:
            event = event.copy()
            event['paths'] = [os.path.relpath(path, self.project_root) for path in event['paths']]
        self.trace_writer.write_record(
            run=self.run_id,
            case=self.case_id,
            variant=self.variant_id,
            step="rollback",
            event=event
        )

    def handle_permission_denial(self, tool_name, permission):
        self.trace_writer.write_record(
            run=self.run_id,
            case=self.case_id,
            variant=self.variant_id,
            step="permission_denial",
            event={
                "tool_name": tool_name,
                "permission": permission
            }
        )

    def handle_test_result(self, result):
        self.trace_writer.write_record(
            run=self.run_id,
            case=self.case_id,
            variant=self.variant_id,
            step="test_result",
            event=result
        )

    def handle_terminal_status(self, status):
        self.trace_writer.write_record(
            run=self.run_id,
            case=self.case_id,
            variant=self.variant_id,
            step="terminal_status",
            event={
                "status": status
            }
        )
