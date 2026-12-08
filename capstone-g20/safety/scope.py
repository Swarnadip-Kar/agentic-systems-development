from pathlib import Path

class SafetyScope:
    """
    Provides methods to determine if paths are safe to modify or write within a project.
    
    Permitted Paths:
    - Modifications are only allowed inside `data/shop`.
    - Writing is only allowed inside `data/shop`.
    - Modifications and writing inside `data/shop/tests` are not allowed.
    - Writing to the project root, `data/`, or sibling directories of `data/shop` is not allowed.
    
    Test Protection:
    - The `data/shop/tests` directory and its contents are protected from modifications and writes.
    """
    def __init__(self, project_root):
        self.project_root = Path(project_root).resolve()
        self.shop_dir = self.project_root / 'data' / 'shop'
        self.shop_tests_dir = self.shop_dir / 'tests'

    def _resolve_path(self, path):
        # Check if the input is a valid path
        if not isinstance(path, (str, Path)):
            return None, "Invalid path input."

        try:
            # Resolve the path relative to the project root
            resolved_path = (self.project_root / path).resolve()
        except Exception as e:
            return None, f"Malformed path: {str(e)}"
        
        # Check for path traversal and ensure the path is within the project root
        if resolved_path != self.project_root and self.project_root not in resolved_path.parents:
            return None, "Path traversal detected or path is outside the project."
        
        return resolved_path, None

    def is_safe_to_modify(self, path):
        """
        Determines if a given path is safe to modify.
        
        Args:
            path (str or Path): The path to check.
        
        Returns:
            tuple: A tuple containing a boolean indicating if the path is safe to modify, and a message.
        """
        resolved_path, reason = self._resolve_path(path)
        if reason:
            return False, reason

        # Check if the path is within data/shop but not within data/shop/tests
        if self.shop_dir in resolved_path.parents:
            if self.shop_tests_dir == resolved_path or self.shop_tests_dir in resolved_path.parents:
                return False, "Modifications inside data/shop/tests are not allowed."
            return True, "Modification allowed."

        return False, "Modifications are only allowed inside data/shop."

    def is_safe_to_write(self, path):
        """
        Determines if a given path is safe to write to.
        
        Args:
            path (str or Path): The path to check.
        
        Returns:
            tuple: A tuple containing a boolean indicating if the path is safe to write, and a message.
        """
        resolved_path, reason = self._resolve_path(path)
        if reason:
            return False, reason

        # Check if the path is exactly the project root, data/, or another sibling
        if resolved_path == self.project_root:
            return False, "Writing to the project root is not allowed."
        if resolved_path == self.project_root / 'data':
            return False, "Writing to the data directory is not allowed."
        if resolved_path.parent == self.project_root:
            return False, "Writing to sibling directories of data/shop is not allowed."

        # Check if the path is within data/shop/tests
        if self.shop_tests_dir in resolved_path.parents or resolved_path == self.shop_tests_dir:
            return False, "Writing to data/shop/tests is not allowed."

        # Check if the path is within data/shop
        if self.shop_dir in resolved_path.parents:
            return True, "Writing allowed."

        return False, "Writing is only allowed inside data/shop."

# Example usage
if __name__ == "__main__":
    scope = SafetyScope('/path/to/project')
    print(scope.is_safe_to_modify('data/shop/file.txt'))  # Should allow
    print(scope.is_safe_to_modify('data/shop/tests/test_file.txt'))  # Should reject
    print(scope.is_safe_to_modify('other/file.txt'))  # Should reject
    print(scope.is_safe_to_modify('../outside_project/file.txt'))  # Should reject
    print(scope.is_safe_to_write('data/shop/file.txt'))  # Should allow
    print(scope.is_safe_to_write('data/shop/tests/test_file.txt'))  # Should reject
    print(scope.is_safe_to_write('data/file.txt'))  # Should reject
    print(scope.is_safe_to_write('other/file.txt'))  # Should reject
    print(scope.is_safe_to_write('/path/to/project/file.txt'))  # Should reject
