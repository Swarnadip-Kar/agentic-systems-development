import pytest
from pathlib import Path
from safety.rollback import RollbackManager
from safety.scope import SafetyScope

@pytest.fixture
def setup_temp_project_tree(tmp_path):
    # Create a temporary project structure
    project_root = tmp_path / "project"
    project_root.mkdir()

    # Create a source file inside data/shop
    shop_dir = project_root / "data" / "shop"
    shop_dir.mkdir(parents=True)
    source_file = shop_dir / "example.py"
    source_file.write_text("original content")

    # Store the original content
    original_content = "original content"

    # Define modified content
    modified_content = "modified content"

    # Create an unrelated project file
    unrelated_file = project_root / "unrelated.txt"
    unrelated_file.write_text("unrelated content")

    # Create a protected test file
    test_dir = project_root / "data" / "shop" / "tests"
    test_dir.mkdir(parents=True)
    test_file = test_dir / "test_example.py"
    test_file.write_text("protected test content")

    # Define a new file path that is not created
    new_file_path = shop_dir / "created_by_task.py"

    return {
        "project_root": project_root,
        "source_file": source_file,
        "original_content": original_content,
        "modified_content": modified_content,
        "unrelated_file": unrelated_file,
        "test_file": test_file,
        "new_file_path": new_file_path
    }

def test_rollback_captures_and_restores_source_file(setup_temp_project_tree):
    project_root = setup_temp_project_tree["project_root"]
    source_file = setup_temp_project_tree["source_file"]
    modified_content = setup_temp_project_tree["modified_content"]
    unrelated_file = setup_temp_project_tree["unrelated_file"]
    test_file = setup_temp_project_tree["test_file"]
    original_content = setup_temp_project_tree["original_content"]

    # Set up the rollback manager
    scope = SafetyScope(project_root)
    allowed_paths = [str(source_file.relative_to(project_root))]
    events = []
    rollback_manager = RollbackManager(str(project_root), scope, allowed_paths, "run_id", "case_id", events.append)

    # Capture the current state
    rollback_manager.capture()

    # Modify the source file
    source_file.write_text(modified_content)

    # Modify the unrelated file
    unrelated_file.write_text("modified unrelated content")

    # Modify the protected test file
    test_file.write_text("modified test content")

    # Restore the captured state
    result = rollback_manager.restore_on_red()

    # Verify the source file is restored
    assert source_file.read_text() == original_content

    # Verify the unrelated file retains its modified content
    assert unrelated_file.read_text() == "modified unrelated content"

    # Verify the protected test file retains its modified content
    assert test_file.read_text() == "modified test content"

    # Verify the restored paths
    assert result["restored"] == ["data/shop/example.py"]
    assert result["gate_record"]["event_type"] == "rollback_on_red"

def test_rollback_removes_absent_allowlisted_source_file(setup_temp_project_tree):
    project_root = setup_temp_project_tree["project_root"]
    source_file = setup_temp_project_tree["source_file"]
    unrelated_file = setup_temp_project_tree["unrelated_file"]
    test_file = setup_temp_project_tree["test_file"]
    new_file_path = setup_temp_project_tree["new_file_path"]

    # Set up the rollback manager
    scope = SafetyScope(project_root)
    allowed_paths = [str(source_file.relative_to(project_root)), str(new_file_path.relative_to(project_root))]
    events = []
    rollback_manager = RollbackManager(str(project_root), scope, allowed_paths, "run_id", "case_id", events.append)

    # Capture the current state (new_file_path does not exist yet)
    rollback_manager.capture()

    # Create the new file
    new_file_path.write_text("new content")

    # Modify the unrelated file
    unrelated_file.write_text("modified unrelated content")

    # Modify the protected test file
    test_file.write_text("modified test content")

    # Restore the captured state
    rollback_manager.restore_on_red()

    # Verify the new file is gone
    assert not new_file_path.exists()

    # Verify the existing source file is unchanged
    assert source_file.read_text() == "original content"

    # Verify the unrelated file retains its modified content
    assert unrelated_file.read_text() == "modified unrelated content"

    # Verify the protected test file retains its modified content
    assert test_file.read_text() == "modified test content"

    # Perform a second restore
    rollback_manager.restore_on_red()

    # Verify the new file is still gone
    assert not new_file_path.exists()

    # Verify the existing source file is still unchanged
    assert source_file.read_text() == "original content"

    # Verify the unrelated file retains its modified content
    assert unrelated_file.read_text() == "modified unrelated content"

    # Verify the protected test file retains its modified content
    assert test_file.read_text() == "modified test content"

def test_rollback_emits_structured_event(setup_temp_project_tree):
    project_root = setup_temp_project_tree["project_root"]
    source_file = setup_temp_project_tree["source_file"]
    unrelated_file = setup_temp_project_tree["unrelated_file"]
    test_file = setup_temp_project_tree["test_file"]

    # Set up the rollback manager
    scope = SafetyScope(project_root)
    allowed_paths = [str(source_file.relative_to(project_root))]
    events = []
    rollback_manager = RollbackManager(str(project_root), scope, allowed_paths, "run_id", "case_id", events.append)

    # Capture the current state
    rollback_manager.capture()

    # Modify the source file
    source_file.write_text("modified content")

    # Modify the unrelated file
    unrelated_file.write_text("modified unrelated content")

    # Modify the protected test file
    test_file.write_text("modified test content")

    # Restore the captured state
    result = rollback_manager.restore_on_red()

    # Verify exactly one structured rollback_on_red event is emitted
    assert len(events) == 1
    event = events[0]
    assert event["event_type"] == "rollback_on_red"
    assert event["run_id"] == "run_id"
    assert event["case_id"] == "case_id"
    assert event["allowed_paths"] == ["data/shop/example.py"]
    assert event["restored_paths"] == ["data/shop/example.py"]

    # Verify the gate_record equals the event
    assert result["gate_record"] == event

def test_second_capture_keeps_original_baseline(setup_temp_project_tree):
    project_root = setup_temp_project_tree["project_root"]
    source_file = setup_temp_project_tree["source_file"]
    modified_content = setup_temp_project_tree["modified_content"]
    original_content = setup_temp_project_tree["original_content"]

    # Set up the rollback manager
    scope = SafetyScope(project_root)
    allowed_paths = [str(source_file.relative_to(project_root))]
    events = []
    rollback_manager = RollbackManager(str(project_root), scope, allowed_paths, "run_id", "case_id", events.append)

    # First capture
    rollback_manager.capture()

    # Modify the source file
    source_file.write_text(modified_content)

    # Second capture should not overwrite the original baseline
    rollback_manager.capture()

    # Restore the captured state
    rollback_manager.restore_on_red()

    # Verify the source file is restored to the original content
    assert source_file.read_text() == original_content

def test_rollback_does_not_delete_external_file_through_replaced_parent_symlink(
    setup_temp_project_tree,
):
    project_root = setup_temp_project_tree["project_root"]
    shop_dir = project_root / "data" / "shop"
    target = shop_dir / "generated" / "new_module.py"
    outside_dir = project_root.parent / "outside"
    outside_dir.mkdir()
    outside_file = outside_dir / "new_module.py"
    outside_file.write_text("keep this external file")

    scope = SafetyScope(project_root)
    events = []
    manager = RollbackManager(
        str(project_root),
        scope,
        [str(target.relative_to(project_root))],
        "run_id",
        "case_id",
        events.append,
    )
    manager.capture()

    # Replace the previously absent parent directory with an external symlink.
    (shop_dir / "generated").symlink_to(outside_dir, target_is_directory=True)

    result = manager.restore_on_red()

    assert outside_file.read_text() == "keep this external file"
    assert result["restored"] == []
    assert any(
        event.get("event_type") == "restore_rejected"
        for event in events
    )

def test_each_restore_call_emits_one_event(setup_temp_project_tree):
    project_root = setup_temp_project_tree["project_root"]
    source_file = setup_temp_project_tree["source_file"]
    modified_content = setup_temp_project_tree["modified_content"]

    # Set up the rollback manager
    scope = SafetyScope(project_root)
    allowed_paths = [str(source_file.relative_to(project_root))]
    events = []
    rollback_manager = RollbackManager(str(project_root), scope, allowed_paths, "run_id", "case_id", events.append)

    # Capture the current state
    rollback_manager.capture()

    # Modify the source file
    source_file.write_text(modified_content)

    # Call restore_on_red() twice
    rollback_manager.restore_on_red()
    rollback_manager.restore_on_red()

    # Verify the event count equals the number of restore calls
    assert len(events) == 2
    assert all(event["event_type"] == "rollback_on_red" for event in events)
