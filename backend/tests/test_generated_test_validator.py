
import pytest

from app.schemas.ai_test_generation import GeneratedTestInput
from app.services.generated_test_validator import GeneratedTestValidator


@pytest.fixture
def validator():
    return GeneratedTestValidator()


def create_generated_test(code: str) -> GeneratedTestInput:
    return GeneratedTestInput(
        file_path="tests/test_generated.py",
        test_code=code,
    )


def test_accepts_valid_pytest_code(validator):
    generated_test = create_generated_test(
        """
import pytest


def test_addition():
    assert 2 + 2 == 4
"""
    )

    result = validator.validate(generated_test)

    assert result.is_valid is True
    assert result.errors == ()


def test_rejects_invalid_python_syntax(validator):
    generated_test = create_generated_test(
        "def test_example(:\n    pass"
    )

    result = validator.validate(generated_test)

    assert result.is_valid is False
    assert "invalid Python syntax" in result.errors[0]


@pytest.mark.parametrize(
    "module",
    [
        "os",
        "subprocess",
        "socket",
        "requests",
    ],
)
def test_rejects_unsafe_imports(validator, module):
    generated_test = create_generated_test(
        f"import {module}\n"
    )

    result = validator.validate(generated_test)

    assert result.is_valid is False
    assert any("Import is not allowed" in error for error in result.errors)


@pytest.mark.parametrize(
    "function_name",
    [
        "eval",
        "exec",
        "compile",
        "__import__",
        "open",
        "input",
        "breakpoint",
    ],
)
def test_rejects_forbidden_function_calls(validator, function_name):
    generated_test = create_generated_test(
        f"def test_example():\n    {function_name}('danger')\n"
    )

    result = validator.validate(generated_test)

    assert result.is_valid is False
    assert any("Function call is not allowed" in error for error in result.errors)


@pytest.mark.parametrize(
    "attribute",
    [
        "system",
        "popen",
        "Popen",
        "run",
        "connect",
        "urlopen",
    ],
)
def test_rejects_forbidden_attribute_access(validator, attribute):
    generated_test = create_generated_test(
        f"def test_example(obj):\n    obj.{attribute}()\n"
    )

    result = validator.validate(generated_test)

    assert result.is_valid is False
    assert any("Attribute access is not allowed" in error for error in result.errors)


def test_rejects_oversized_test_file(validator):
    generated_test = create_generated_test(
        "x = 1\n" * 6668
    )

    result = validator.validate(generated_test)

    assert result.is_valid is False
    assert "exceeds the size limit" in result.errors[0]


def test_accepts_unittest_import(validator):
    generated_test = create_generated_test(
        """
import unittest


class TestExample(unittest.TestCase):
    def test_addition(self):
        self.assertEqual(2 + 2, 4)
"""
    )

    result = validator.validate(generated_test)

    assert result.is_valid is True
    assert result.errors == ()


def test_collects_multiple_security_errors(validator):
    generated_test = create_generated_test(
        """
import os

def test_example():
    eval("1 + 1")
"""
    )

    result = validator.validate(generated_test)

    assert result.is_valid is False
    assert len(result.errors) >= 2


@pytest.mark.parametrize(
    "function_name",
    [
        "getattr",
        "setattr",
        "delattr",
        "globals",
        "locals",
        "vars",
        "dir",
        "memoryview",
    ],
)
def test_rejects_dynamic_execution_helpers(validator, function_name):
    generated_test = create_generated_test(
        f"def test_example():\n    {function_name}(object())\n"
    )

    result = validator.validate(generated_test)

    assert result.is_valid is False
    assert any(
        "Function call is not allowed" in error
        for error in result.errors
    )


@pytest.mark.parametrize(
    "attribute",
    [
        "__class__",
        "__globals__",
        "__dict__",
        "__subclasses__",
        "__init__",
    ],
)
def test_rejects_dunder_attribute_access(validator, attribute):
    generated_test = create_generated_test(
        f"def test_example(obj):\n    return obj.{attribute}\n"
    )

    result = validator.validate(generated_test)

    assert result.is_valid is False
    assert any(
        "Dunder attribute access is not allowed" in error
        for error in result.errors
    )


@pytest.mark.parametrize(
    "code",
    [
        "import os as operating_system",
        "from os import system",
        "from subprocess import run",
        "from . import helper",
        "from ..services import something",
    ],
)
def test_rejects_indirect_and_relative_imports(validator, code):
    generated_test = create_generated_test(code)

    result = validator.validate(generated_test)

    assert result.is_valid is False
    assert any(
        "Import is not allowed" in error
        or "Relative imports are not allowed" in error
        for error in result.errors
    )


def test_accepts_aliased_allowed_import(validator):
    generated_test = create_generated_test(
        """
import datetime as dt

def test_datetime():
    assert dt.datetime is not None
"""
    )

    result = validator.validate(generated_test)

    assert result.is_valid is True
    assert result.errors == ()


def test_rejects_duplicate_generated_file_paths(validator):
    generated_tests = [
        GeneratedTestInput(
            file_path="tests/test_users.py",
            test_code="def test_first():\n    assert True",
        ),
        GeneratedTestInput(
            file_path="tests/test_users.py",
            test_code="def test_second():\n    assert True",
        ),
    ]

    result = validator.validate_batch(generated_tests)

    assert result.is_valid is False
    assert any("Duplicate generated test file path" in error for error in result.errors)


def test_rejects_case_insensitive_duplicate_paths(validator):
    generated_tests = [
        GeneratedTestInput(
            file_path="tests/test_users.py",
            test_code="def test_first():\n    assert True",
        ),
        GeneratedTestInput(
            file_path="tests/Test_Users.py",
            test_code="def test_second():\n    assert True",
        ),
    ]

    result = validator.validate_batch(generated_tests)

    assert result.is_valid is False
    assert any("Duplicate generated test file path" in error for error in result.errors)


def test_accepts_unique_generated_file_paths(validator):
    generated_tests = [
        GeneratedTestInput(
            file_path="tests/test_users.py",
            test_code="def test_users():\n    assert True",
        ),
        GeneratedTestInput(
            file_path="tests/test_repositories.py",
            test_code="def test_repositories():\n    assert True",
        ),
    ]

    result = validator.validate_batch(generated_tests)

    assert result.is_valid is True
    assert result.errors == ()


@pytest.mark.parametrize(
    "code",
    [
        "import html.parser",
        "from html.parser import HTMLParser",
    ],
)
def test_accepts_safe_testing_imports(validator, code):
    generated_test = create_generated_test(code)

    result = validator.validate(generated_test)

    assert result.is_valid is True
    assert result.errors == ()


@pytest.mark.parametrize(
    "code",
    [
        "import pathlib",
        "from pathlib import Path",
    ],
)
def test_rejects_pathlib_imports(validator, code):
    generated_test = create_generated_test(code)

    result = validator.validate(generated_test)

    assert result.is_valid is False
    assert any("Import is not allowed: pathlib" in error for error in result.errors)

def test_accepts_init_method(validator):
    generated_test = create_generated_test(
        """
class Example:
    def __init__(self, value):
        self.value = value


def test_example():
    assert Example(10).value == 10
"""
    )

    result = validator.validate(generated_test)

    assert result.is_valid is True
    assert result.errors == ()
