
from pydantic import BaseModel, ConfigDict, Field, field_validator


class GeneratedTestInput(BaseModel):
    """Validated structure for one AI-generated test file."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    file_path: str = Field(
        min_length=1,
        max_length=1000,
    )

    test_code: str = Field(
        min_length=1,
        max_length=50000,
    )

    @field_validator("file_path")
    @classmethod
    def validate_file_path(cls, value: str) -> str:
        parts = value.split("/")

        if not value.startswith("tests/"):
            raise ValueError(
                "Generated test files must be inside the tests directory."
            )

        if "\\" in value or "\x00" in value:
            raise ValueError("Invalid generated test file path.")

        if any(part in {"", ".", ".."} for part in parts):
            raise ValueError("Invalid generated test file path.")

        if value.startswith("/") or ":" in value:
            raise ValueError("Absolute paths are not allowed.")

        if not value.endswith(".py"):
            raise ValueError("Generated test files must use .py extension.")

        if any(part.startswith(".") for part in parts):
            raise ValueError("Hidden test file paths are not allowed.")

        return value

    @field_validator("test_code")
    @classmethod
    def validate_test_code(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Generated test code cannot be empty.")

        return value


class AITestGenerationResponse(BaseModel):
    """Validated response from the AI test-generation provider."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(
        min_length=1,
        max_length=10000,
    )

    tests: list[GeneratedTestInput] = Field(
        min_length=1,
        max_length=20,
    )
