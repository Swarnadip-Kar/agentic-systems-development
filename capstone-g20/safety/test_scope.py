import pytest
import tempfile
from pathlib import Path
from safety.scope import SafetyScope

@pytest.fixture
def setup_test_environment():
    with tempfile.TemporaryDirectory() as tmpdir:
        project_root = Path(tmpdir)
        data_shop = project_root / 'data' / 'shop'
        data_shop_tests = data_shop / 'tests'
        data_shop.mkdir(parents=True, exist_ok=True)
        data_shop_tests.mkdir(parents=True, exist_ok=True)

        # Create a file inside data/shop
        file_inside_shop = data_shop / 'file.txt'
        file_inside_shop.touch()

        # Create a file inside data/shop/tests
        file_inside_shop_tests = data_shop_tests / 'test_file.txt'
        file_inside_shop_tests.touch()

        # Create a symlink inside data/shop pointing outside data/shop
        outside_file = project_root / 'outside_file.txt'
        outside_file.touch()
        symlink_inside_shop = data_shop / 'symlink_to_outside'
        try:
            symlink_inside_shop.symlink_to(outside_file)
            symlink_created = True
        except OSError:
            symlink_created = False

        # Create a symlink inside data/shop pointing to data/shop/tests
        symlink_to_tests = data_shop / 'symlink_to_tests'
        try:
            symlink_to_tests.symlink_to(data_shop_tests)
            symlink_to_tests_created = True
        except OSError:
            symlink_to_tests_created = False

        yield {
            'project_root': project_root,
            'data_shop': data_shop,
            'data_shop_tests': data_shop_tests,
            'file_inside_shop': file_inside_shop,
            'file_inside_shop_tests': file_inside_shop_tests,
            'symlink_inside_shop': symlink_inside_shop,
            'symlink_created': symlink_created,
            'outside_file': outside_file,
            'symlink_to_tests': symlink_to_tests,
            'symlink_to_tests_created': symlink_to_tests_created
        }

def test_file_inside_data_shop_allowed(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/file.txt')
    assert result is True, message

def test_file_inside_data_shop_tests_rejected(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/tests/test_file.txt')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_data_shop_tests_directory_rejected(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/tests/')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_file_outside_data_shop_rejected(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('other/file.txt')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_path_traversal_outside_project_rejected(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('../outside_project/file.txt')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_symlink_inside_data_shop_pointing_outside_rejected(setup_test_environment):
    if not setup_test_environment['symlink_created']:
        pytest.skip("Symlink creation not supported on this OS")
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/symlink_to_outside')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_absolute_path_inside_data_shop_allowed(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify(str(setup_test_environment['file_inside_shop']))
    assert result is True, message

def test_absolute_path_outside_project_rejected(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('/absolute/path/outside/project/file.txt')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_nested_directory_inside_data_shop_allowed(setup_test_environment):
    nested_dir = setup_test_environment['data_shop'] / 'nested'
    nested_dir.mkdir(parents=True, exist_ok=True)
    nested_file = nested_dir / 'nested_file.txt'
    nested_file.touch()
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/nested/nested_file.txt')
    assert result is True, message

def test_normalized_path_resolving_inside_data_shop_allowed(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/tests/../file.txt')
    assert result is True, message

def test_normalized_path_escaping_data_shop_rejected(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/../../other/file.txt')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_existing_shop_source_file_allowed(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/file.txt')
    assert result is True, message

def test_existing_nested_shop_source_directory_allowed(setup_test_environment):
    nested_dir = setup_test_environment['data_shop'] / 'nested'
    nested_dir.mkdir(parents=True, exist_ok=True)
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/nested/')
    assert result is True, message

def test_normalized_path_resolving_into_tests_rejected(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/tests/../tests/test_file.txt')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_path_traversal_staying_in_project_but_escaping_data_shop_rejected(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/../../other/file.txt')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_absolute_path_outside_project_rejected_specific(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify(str(setup_test_environment['project_root'] / '..' / 'outside_project' / 'file.txt'))
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_symlink_inside_data_shop_pointing_to_tests_rejected(setup_test_environment):
    if not setup_test_environment['symlink_to_tests_created']:
        pytest.skip("Symlink creation not supported on this OS")
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/symlink_to_tests')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_not_yet_created_source_file_allowed(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('data/shop/new_file.txt')
    assert result is True, message

def test_empty_input_rejected(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify('')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_non_string_input_rejected(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_modify(12345)
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_is_safe_to_write_data_shop_file_allowed(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_write('data/shop/file.txt')
    assert result is True, message

def test_is_safe_to_write_data_shop_tests_file_denied(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_write('data/shop/tests/test_file.txt')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_is_safe_to_write_data_file_denied(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_write('data/file.txt')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"

def test_is_safe_to_write_project_root_denied(setup_test_environment):
    scope = SafetyScope(setup_test_environment['project_root'])
    result, message = scope.is_safe_to_write('.')
    assert result is False, message
    assert isinstance(message, str) and message, "Message should be a non-empty string"
