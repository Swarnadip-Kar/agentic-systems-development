from pathlib import Path
from typing import Callable, Optional, List, Dict
from safety.scope import SafetyScope

class RollbackManager:
    """
    Manages capturing and restoring files to their original state within a specified scope.
    
    Snapshot Scope:
    - Captures baseline bytes for existing allowlisted source files.
    - Notes which allowlisted paths were absent at capture.
    
    Rollback Behavior:
    - Restores files to their captured baseline if they have been modified.
    - Recreates files if they were deleted.
    - Removes only files that were created during the task and were absent at capture.
    
    Rollback Event Semantics:
    Each restore_on_red() call emits exactly one structured rollback_on_red event through on_event (if provided).
    Rejected paths additionally emit capture_rejected, path_not_a_file or restore_rejected dict events.
    A second capture() never overwrites an existing baseline.
    """
    def __init__(self, project_root: str, scope: 'SafetyScope', allowed_paths: List[str], run_id: str, case_id: str, on_event: Optional[Callable] = None):
        self.project_root = Path(project_root).resolve()
        self.scope = scope
        self.allowed_paths = allowed_paths
        self.run_id = run_id
        self.case_id = case_id
        self.on_event = on_event
        self.baseline_captures = {}
        self.captured_paths = set()
        self.absent_at_capture = set()

    def _to_abs(self, path_str: str) -> Path:
        return (self.project_root / path_str).resolve()

    def _to_rel(self, abs_path: Path) -> Optional[str]:
        try:
            return abs_path.relative_to(self.project_root).as_posix()
        except ValueError:
            return None

    def capture(self):
        """
        Captures the baseline content of files within the allowed paths.
        """
        for path_str in self.allowed_paths:
            path = self._to_abs(path_str)
            if path in self.baseline_captures or path in self.absent_at_capture:
                continue

            allowed, reason = self.scope.is_safe_to_modify(path)
            if not allowed:
                if self.on_event:
                    self.on_event({"event_type": "capture_rejected", "path": str(path), "reason": reason})
                continue

            if path.exists():
                if path.is_file():
                    with open(path, 'rb') as file:
                        self.baseline_captures[path] = file.read()
                    self.captured_paths.add(path)
                else:
                    if self.on_event:
                        self.on_event({"event_type": "path_not_a_file", "path": str(path)})
            else:
                self.absent_at_capture.add(path)

    def restore_on_red(self) -> Dict[str, List[str]]:
        """
        Restores files to their captured baseline if they have been modified or removed.
        
        Returns:
            dict: A dictionary containing details of the restoration process.
        """
        restored_files = []

        for path, baseline_content in self.baseline_captures.items():
            allowed, reason = self.scope.is_safe_to_write(path)
            if not allowed:
                if self.on_event:
                    self.on_event({"event_type": "restore_rejected", "path": str(path), "reason": reason})
                continue

            if path.exists() and path.is_file():
                with open(path, 'rb') as file:
                    current_content = file.read()

                if current_content != baseline_content:
                    with open(path, 'wb') as file:
                        file.write(baseline_content)
                    rel_path = self._to_rel(path)
                    if rel_path:
                        restored_files.append(rel_path)
            else:
                # Recreate the file if it was deleted
                with open(path, 'wb') as file:
                    file.write(baseline_content)
                rel_path = self._to_rel(path)
                if rel_path:
                    restored_files.append(rel_path)

        for path in self.absent_at_capture:
            # Revalidate at restore time: a parent directory may have been
            # replaced with a symlink since capture. Never unlink through it.
            allowed, reason = self.scope.is_safe_to_write(path)
            if not allowed:
                if self.on_event:
                    self.on_event({
                        "event_type": "restore_rejected",
                        "path": str(path),
                        "reason": reason,
                    })
                continue

            if path.exists() and path.is_file():
                path.unlink()
                rel_path = self._to_rel(path)
                if rel_path:
                    restored_files.append(rel_path)

        restored_files.sort()
        gate_record = {
            "event_type": "rollback_on_red",
            "run_id": self.run_id,
            "case_id": self.case_id,
            "allowed_paths": [rel_path for rel_path in [self._to_rel(self._to_abs(p)) for p in self.allowed_paths] if rel_path],
            "restored_paths": restored_files
        }

        if self.on_event:
            self.on_event(gate_record)

        return {"restored": restored_files, "gate_record": gate_record}
