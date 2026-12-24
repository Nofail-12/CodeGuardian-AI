
from dataclasses import dataclass


@dataclass(frozen=True)
class DockerTestExecutionResult:
    """Represents the result of a sandboxed pytest execution."""

    status: str
    exit_code: int | None
    stdout: str
    stderr: str
    execution_time_seconds: float
    timed_out: bool
    output_truncated: bool
