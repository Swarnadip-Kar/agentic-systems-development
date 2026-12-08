from safety.scope import SafetyScope
from safety.rollback import RollbackManager
import os
import subprocess
import re

class ShopTools:
    def __init__(self, project_root, rollback_manager, permissions):
        self.project_root = project_root
        self.safety_scope = SafetyScope(project_root)
        self.rollback_manager = rollback_manager
        self.permissions = permissions
        self.tools = {
            'read_file': {
                'function': self._read_file,
                'permission': 'read',
                'schema': {
                    'type': 'object',
                    'properties': {
                        'path': {
                            'type': 'string',
                            'description': 'Relative path to the file within the project.'
                        }
                    },
                    'required': ['path']
                }
            },
            'apply_patch': {
                'function': self._apply_patch,
                'permission': 'write',
                'schema': {
                    'type': 'object',
                    'properties': {
                        'path': {
                            'type': 'string',
                            'description': 'Relative path to the file within the project.'
                        },
                        'old_text': {
                            'type': 'string',
                            'description': 'The exact text to be replaced.'
                        },
                        'new_text': {
                            'type': 'string',
                            'description': 'The new text to replace the old text with.'
                        }
                    },
                    'required': ['path', 'old_text', 'new_text']
                }
            },
            'run_tests': {
                'function': self._run_tests,
                'permission': 'read',
                'schema': {}
            },
            'git_restore': {
                'function': self._git_restore,
                'permission': 'write',
                'schema': {}
            }
        }

    def _read_file(self, path):
        """
        Read an existing regular source file under data/shop/, returning relative path, text, and line count.
        Reject tests, directories, missing paths, and paths outside the package with structured errors.

        :param path: Relative path to the file within the project.
        :return: Dictionary with 'status', 'tool', 'data' (containing 'relative_path', 'text', 'line_count') on success.
                 Dictionary with 'status', 'tool', 'error' on failure.
        """
        absolute_path = os.path.join(self.project_root, path)

        # Check if the path is safe to access
        allowed, reason = self.safety_scope.is_safe_to_modify(absolute_path)
        if not allowed:
            return create_error_result('read_file', f"Access to path '{path}' is not allowed: {reason}")

        # Check if the path exists and is a file
        if not os.path.isfile(absolute_path):
            return create_error_result('read_file', f"File '{path}' does not exist or is not a regular file.")

        # Check if the path is within the data/shop directory and not a test file
        if not path.startswith('data/shop/') or path.startswith('data/shop/tests/'):
            return create_error_result('read_file', f"Path '{path}' is not within the data/shop directory or is a test file.")

        try:
            with open(absolute_path, 'r', encoding='utf-8') as file:
                text = file.read()
                line_count = len(text.splitlines())
                return create_success_result('read_file', {
                    'relative_path': path,
                    'text': text,
                    'line_count': line_count
                })
        except Exception as e:
            return create_error_result('read_file', f"Error reading file '{path}': {str(e)}")

    def _apply_patch(self, path, old_text, new_text):
        """
        Apply an exact-replacement patch to a file. The old text must occur exactly once.

        :param path: Relative path to the file within the project.
        :param old_text: The exact text to be replaced.
        :param new_text: The new text to replace the old text with.
        :return: Dictionary with 'status', 'tool', 'data' (containing 'relative_path', 'original_text', 'new_text', 'changed_line_count') on success.
                 Dictionary with 'status', 'tool', 'error' on failure.
        """
        read_result = self._read_file(path)
        if read_result['status'] == 'error':
            return read_result

        original_text = read_result['data']['text']

        # Empty old_text means "add this new code at the end of the file"
        # (models use this to add an extracted helper function).
        if old_text == "":
            if not new_text.strip():
                return create_error_result('apply_patch', "old_text and new_text are both empty.")
            if "\\n" in new_text and "\n" not in new_text:
                new_text = new_text.replace("\\n", "\n")
            sep = "" if original_text.endswith("\n\n") else ("\n" if original_text.endswith("\n") else "\n\n")
            old_text = original_text
            new_text = original_text + sep + new_text.strip("\n") + "\n"

        occurrences = original_text.count(old_text)

        # Models often double-escape newlines (backslash + n). If the exact
        # text is absent, retry once with those sequences decoded.
        if occurrences == 0 and "\\n" in old_text:
            decoded_old = old_text.replace("\\n", "\n")
            if original_text.count(decoded_old) > 0:
                old_text = decoded_old
                new_text = new_text.replace("\\n", "\n")
                occurrences = original_text.count(old_text)

        # Fallback: ignore trailing whitespace on each line (source files have
        # blank lines containing spaces that models cannot see).
        if occurrences == 0:
            src_lines = original_text.split("\n")
            old_lines = [l.rstrip() for l in old_text.split("\n")]
            n = len(old_lines)
            hits = [i for i in range(len(src_lines) - n + 1)
                    if [l.rstrip() for l in src_lines[i:i + n]] == old_lines]
            if len(hits) == 1:
                i = hits[0]
                old_text = "\n".join(src_lines[i:i + n])
                occurrences = 1
            else:
                # Second try: also ignore leading indentation. If the model
                # dropped the first line's indent, re-add the file's indent.
                strip_old = [l.strip() for l in old_text.split("\n")]
                hits = [i for i in range(len(src_lines) - n + 1)
                        if [l.strip() for l in src_lines[i:i + n]] == strip_old]
                if len(hits) == 1:
                    i = hits[0]
                    first_indent = src_lines[i][:len(src_lines[i]) - len(src_lines[i].lstrip())]
                    if not old_text[:1].isspace():
                        new_text = first_indent + new_text
                    old_text = "\n".join(src_lines[i:i + n])
                    occurrences = 1

        if occurrences == 0:
            first = next((l.strip() for l in old_text.split("\n") if l.strip()), "")
            nearest = [f"{i + 1}: {l}" for i, l in enumerate(original_text.split("\n"))
                       if first and first[:30] in l][:3]
            hint = (" Nearest lines in file: " + " | ".join(nearest)) if nearest else \
                   " Re-read the file and copy old_text exactly."
            return create_error_result('apply_patch', f"No match found for old text in file '{path}'.{hint}")
        elif occurrences > 1:
            return create_error_result('apply_patch', f"Ambiguous match: old text occurs {occurrences} times in file '{path}'.")

        if new_text == "" and old_text.endswith("\n"):
            idx = original_text.find(old_text)
            ls = original_text.rfind("\n", 0, idx) + 1
            if idx > ls and original_text[ls:idx].strip() == "":
                old_text = original_text[ls:idx] + old_text

        new_text_content = original_text.replace(old_text, new_text, 1)
        original_line_count = read_result['data']['line_count']
        new_line_count = len(new_text_content.splitlines())
        changed_line_count = new_line_count - original_line_count

        absolute_path = os.path.join(self.project_root, path)

        # Check if the path is safe to modify
        allowed, reason = self.safety_scope.is_safe_to_modify(absolute_path)
        if not allowed:
            return create_error_result('apply_patch', f"Access to path '{path}' is not allowed: {reason}")

        # Write the new content to the file
        try:
            with open(absolute_path, 'w', encoding='utf-8') as file:
                file.write(new_text_content)
        except Exception as e:
            return create_error_result('apply_patch', f"Error writing to file '{path}': {str(e)}")

        return create_success_result('apply_patch', {
            'relative_path': path,
            'original_text': old_text,
            'new_text': new_text,
            'changed_line_count': changed_line_count
        })

    def _run_tests(self, **_ignored):
        """Run the shop tests and report their actual pytest outcome."""
        try:
            result = subprocess.run(
                ["pytest", "data/shop/tests", "-q"],
                cwd=self.project_root,
                timeout=30,
                capture_output=True,
                text=True,
            )

            output = "\n".join(
                part for part in (result.stdout, result.stderr) if part
            )
            summary = None

            for line in reversed(output.splitlines()):
                if re.search(r"\bin \d+(?:\.\d+)?s\s*$", line):
                    summary = line.strip()
                    break

            counts = {
                "passed": 0,
                "failed": 0,
                "errors": 0,
                "skipped": 0,
            }

            if summary:
                for key in counts:
                    match = re.search(rf"(\d+) {key}", summary)
                    if match:
                        counts[key] = int(match.group(1))

            first_failure = next(
                (line.strip() for line in output.splitlines()
                 if "FAILED " in line or "ERROR " in line),
                None,
            )

            data = {
                "exit_code": result.returncode,
                **counts,
                "first_failure": first_failure,
                "summary": summary,
                "output": output[-4000:],
            }

            if not summary and result.returncode == 0:
                return create_error_result(
                    "run_tests",
                    f"Could not parse pytest summary: {output[-2000:]}",
                )

            return create_success_result("run_tests", data)

        except subprocess.TimeoutExpired:
            return create_error_result(
                "run_tests", "Test execution timed out after 30 seconds."
            )
        except Exception as e:
            return create_error_result("run_tests", f"Error running tests: {e}")

    def _git_restore(self):
        """
        Restore files to their original state if the final test result is red.

        :return: Dictionary with 'status', 'tool', 'data' on success.
                 Dictionary with 'status', 'tool', 'error' on failure.
        """
        try:
            restore_result = self.rollback_manager.restore_on_red()
            return create_success_result('git_restore', restore_result)
        except Exception as e:
            return create_error_result('git_restore', f"Error during restore: {str(e)}")

    def dispatch(self, tool_name, **kwargs):
        """
        Dispatch a tool call based on the tool name and provided arguments.

        :param tool_name: Name of the tool to be executed.
        :param kwargs: Arguments for the tool.
        :return: Result of the tool execution.
        """
        if tool_name not in self.tools:
            return create_error_result('dispatch', f"Unknown tool: {tool_name}")

        tool_info = self.tools[tool_name]
        permission = tool_info['permission']

        if not self.has_permission(permission):
            return create_error_result('dispatch', f"Permission denied for tool: {tool_name}")

        return tool_info['function'](**kwargs)

    def has_permission(self, permission):
        """
        Check if the current user has the specified permission.

        :param permission: Permission type ('read' or 'write').
        :return: True if the user has the permission, False otherwise.
        """
        return permission in self.permissions

def create_success_result(tool_name, data):
    """
    Create a dictionary representing a successful tool execution result.

    :param tool_name: Name of the tool that was executed.
    :param data: JSON-serializable data produced by the tool.
    :return: Dictionary with 'status', 'tool', and 'data' keys.
    """
    return {
        'status': 'success',
        'tool': tool_name,
        'data': data
    }


def create_error_result(tool_name, error_message):
    """
    Create a dictionary representing a failed tool execution result.

    :param tool_name: Name of the tool that was executed.
    :param error_message: Error message describing the failure.
    :return: Dictionary with 'status', 'tool', and 'error' keys.
    """
    return {
        'status': 'error',
        'tool': tool_name,
        'error': error_message
    }
