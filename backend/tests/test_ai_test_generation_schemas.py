
import pytest
from pydantic import ValidationError

from app.schemas.ai_test_generation import (
    AITestGenerationResponse,
    GeneratedTestInput,
)


def test_generated_test_input_accepts_valid_data():
    result = GeneratedTestInput(
        file_path="tests/test_auth.py",
        test_code="def test_authentication():\n    assert True",
    )

    assert result.file_path == "tests/test_auth.py"
    assert "test_authentication" in result.test_code


@pytest.mark.parametrize(
    "file_path",
    [
        "../app/main.py",
        "tests/../../app/main.py",
        "app/test_auth.py",
        "tests/test_auth.txt",
        r"tests\test_auth.py",
        "/tests/test_auth.py",
        "C:/tests/test_auth.py",
        "tests//test_auth.py",
        "tests/./test_auth.py",
        "tests/",
        "tests/\x00test_auth.py",
        "tests/.hidden.py",
        "tests/.hidden/test_auth.py",
    ],
)
def test_generated_test_input_rejects_invalid_paths(file_path):
    with pytest.raises(ValidationError):
        GeneratedTestInput(
            file_path=file_path,
            test_code="def test_example():\n    assert True",
        )


def test_generated_test_input_rejects_empty_code():
    with pytest.raises(ValidationError):
        GeneratedTestInput(
            file_path="tests/test_auth.py",
            test_code="   ",
        )


def test_generated_test_input_rejects_oversized_code():
    with pytest.raises(ValidationError):
        GeneratedTestInput(
            file_path="tests/test_auth.py",
            test_code="x" * 50001,
        )


def test_generated_test_input_rejects_extra_fields():
    with pytest.raises(ValidationError):
        GeneratedTestInput(
            file_path="tests/test_auth.py",
            test_code="def test_example():\n    assert True",
            extra_field="not allowed",
        )


def test_ai_test_generation_response_accepts_valid_data():
    result = AITestGenerationResponse(
        summary="Generated authentication tests.",
        tests=[
            {
                "file_path": "tests/test_auth.py",
                "test_code": "def test_authentication():\n    assert True",
            }
        ],
    )

    assert result.summary == "Generated authentication tests."
    assert len(result.tests) == 1


def test_ai_test_generation_response_rejects_empty_tests():
    with pytest.raises(ValidationError):
        AITestGenerationResponse(
            summary="No tests.",
            tests=[],
        )


def test_ai_test_generation_response_rejects_extra_fields():
    with pytest.raises(ValidationError):
        AITestGenerationResponse(
            summary="Generated tests.",
            tests=[
                {
                    "file_path": "tests/test_auth.py",
                    "test_code": "def test_authentication():\n    assert True",
                }
            ],
            unexpected="not allowed",
        )


def test_ai_test_generation_response_rejects_more_than_20_files():
    with pytest.raises(ValidationError):
        AITestGenerationResponse(
            summary="Too many files.",
            tests=[
                {
                    "file_path": f"tests/test_module_{index}.py",
                    "test_code": "def test_example():\n    assert True",
                }
                for index in range(21)
            ],
        )
