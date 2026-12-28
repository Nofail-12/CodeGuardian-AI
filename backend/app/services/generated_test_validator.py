
import ast
from dataclasses import dataclass

from pathlib import PurePosixPath

from app.schemas.ai_test_generation import GeneratedTestInput


@dataclass(frozen=True)
class GeneratedTestValidationResult:
    """Result of validating one generated test file."""

    is_valid: bool
    errors: tuple[str, ...]

@dataclass(frozen=True)
class GeneratedTestBatchValidationResult:
    """Result of validating a batch of generated test files."""

    is_valid: bool
    errors: tuple[str, ...]


class GeneratedTestValidator:
    """Performs static safety checks on AI-generated Python tests."""

    MAX_FILE_SIZE = 40_000

    ALLOWED_IMPORTS = {
        "pytest",
        "unittest",
        "html.parser",
        "unittest.mock",
        "typing",
        "collections",
        "datetime",
        "decimal",
        "json",
        "math",
        "re",
        "uuid",
    }
    FORBIDDEN_CALLS = {
        "eval",
        "exec",
        "compile",
        "__import__",
        "open",
        "input",
        "breakpoint",
        "getattr",
        "setattr",
        "delattr",
        "globals",
        "locals",
        "vars",
        "dir",
        "memoryview",
    }


    FORBIDDEN_ATTRIBUTES = {
        "system",
        "popen",
        "Popen",
        "run",
        "call",
        "check_call",
        "check_output",
        "connect",
        "urlopen",
        "urlretrieve",
    }

    def validate(
        self,
        generated_test: GeneratedTestInput,
    ) -> GeneratedTestValidationResult:
        """Validate generated Python test code without executing it."""

        errors: list[str] = []

        if len(generated_test.test_code) > self.MAX_FILE_SIZE:
            errors.append("Generated test file exceeds the size limit.")

        try:
            tree = ast.parse(generated_test.test_code)
        except SyntaxError:
            return GeneratedTestValidationResult(
                is_valid=False,
                errors=("Generated test contains invalid Python syntax.",),
            )

        self._validate_imports(tree, errors)
        self._validate_calls(tree, errors)
        self._validate_attributes(tree, errors)

        return GeneratedTestValidationResult(
            is_valid=not errors,
            errors=tuple(errors),
        )

    def validate_batch(
        self,
        generated_tests: list[GeneratedTestInput],
    ) -> GeneratedTestBatchValidationResult:
        """Validate generated tests and reject duplicate file paths."""

        errors: list[str] = []
        seen_paths: set[str] = set()

        for generated_test in generated_tests:
            result = self.validate(generated_test)

            errors.extend(result.errors)

            normalized_path = PurePosixPath(
                generated_test.file_path
            ).as_posix().casefold()

            if normalized_path in seen_paths:
                errors.append(
                    f"Duplicate generated test file path: "
                    f"{generated_test.file_path}"
                )

            seen_paths.add(normalized_path)

        return GeneratedTestBatchValidationResult(
            is_valid=not errors,
            errors=tuple(errors),
        )
    def _validate_imports(
        self,
        tree: ast.AST,
        errors: list[str],
    ) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    module = alias.name

                    if module not in self.ALLOWED_IMPORTS:
                        errors.append(
                            f"Import is not allowed: {module}"
                        )

            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""

                if node.level > 0:
                    errors.append(
                        "Relative imports are not allowed."
                    )
                    continue

                if module not in self.ALLOWED_IMPORTS:
                    errors.append(
                        f"Import is not allowed: {module}"
                    )


    def _validate_calls(
        self,
        tree: ast.AST,
        errors: list[str],
    ) -> None:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            if isinstance(node.func, ast.Name):
                if node.func.id in self.FORBIDDEN_CALLS:
                    errors.append(
                        f"Function call is not allowed: {node.func.id}"
                    )

    def _validate_attributes(
        self,
        tree: ast.AST,
        errors: list[str],
    ) -> None:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Attribute):
                continue

            if node.attr in self.FORBIDDEN_ATTRIBUTES:
                errors.append(
                    f"Attribute access is not allowed: {node.attr}"
                )

            if (
                node.attr.startswith("__")
                and node.attr.endswith("__")
            ):
                errors.append(
                    f"Dunder attribute access is not allowed: {node.attr}"
                )
