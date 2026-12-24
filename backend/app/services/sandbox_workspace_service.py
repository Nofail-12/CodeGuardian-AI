
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


class SandboxWorkspaceError(Exception):
    """Raised when a sandbox workspace cannot be prepared safely."""


@dataclass
class SandboxWorkspace:
    """Owns a temporary workspace and its cleanup lifecycle."""

    temporary_directory: tempfile.TemporaryDirectory
    root_path: Path
    source_path: Path
    tests_path: Path

    def cleanup(self) -> None:
        """Remove the temporary workspace."""
        self.temporary_directory.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.cleanup()


class SandboxWorkspaceService:
    """Prepare isolated temporary workspaces for test execution."""

    MAX_SOURCE_FILES = 100
    MAX_GENERATED_TEST_FILES = 20
    MAX_SOURCE_FILE_SIZE = 1_000_000
    MAX_GENERATED_TEST_SIZE = 40_000
    MAX_TOTAL_WORKSPACE_SIZE = 6_000_000

    def create_workspace(
        self,
        source_files: list[dict],
        generated_tests: list,
    ) -> SandboxWorkspace:
        """Create a workspace containing source and generated tests."""

        if not isinstance(source_files, list):
            raise SandboxWorkspaceError("Invalid source files.")

        if not isinstance(generated_tests, list):
            raise SandboxWorkspaceError("Invalid generated tests.")

        if len(source_files) > self.MAX_SOURCE_FILES:
            raise SandboxWorkspaceError("Too many source files.")

        if not generated_tests:
            raise SandboxWorkspaceError("No generated tests were provided.")

        if len(generated_tests) > self.MAX_GENERATED_TEST_FILES:
            raise SandboxWorkspaceError("Too many generated test files.")

        validated_source = self._validate_files(
            source_files,
            is_generated_test=False,
        )

        validated_tests = self._validate_files(
            generated_tests,
            is_generated_test=True,
        )

        total_size = sum(
            len(content.encode("utf-8"))
            for _, content in validated_source + validated_tests
        )

        if total_size > self.MAX_TOTAL_WORKSPACE_SIZE:
            raise SandboxWorkspaceError(
                "Workspace exceeds the total size limit."
            )

        temporary_directory = tempfile.TemporaryDirectory(
            prefix="codeguardian-"
        )

        try:
            root_path = Path(temporary_directory.name)
            source_path = root_path / "source"
            tests_path = root_path / "tests"

            source_path.mkdir()
            tests_path.mkdir()

            self._write_files(source_path, validated_source)
            self._write_files(tests_path, validated_tests)

            return SandboxWorkspace(
                temporary_directory=temporary_directory,
                root_path=root_path,
                source_path=source_path,
                tests_path=tests_path,
            )

        except Exception as exc:
            temporary_directory.cleanup()

            if isinstance(exc, SandboxWorkspaceError):
                raise

            raise SandboxWorkspaceError(
                "Unable to prepare sandbox workspace."
            ) from exc

    def _validate_files(
        self,
        files: list,
        is_generated_test: bool,
    ) -> list[tuple[str, str]]:
        validated = []
        seen_paths = set()

        for file in files:
            if is_generated_test:
                file_path = getattr(file, "file_path", None)
                content = getattr(file, "test_code", None)
                max_size = self.MAX_GENERATED_TEST_SIZE
                required_prefix = "tests/"
            else:
                if not isinstance(file, dict):
                    raise SandboxWorkspaceError(
                        "Invalid repository source file."
                    )

                file_path = file.get("path")
                content = file.get("content")
                max_size = self.MAX_SOURCE_FILE_SIZE
                required_prefix = None

            if not isinstance(file_path, str):
                raise SandboxWorkspaceError("Invalid file path.")

            if not isinstance(content, str):
                raise SandboxWorkspaceError("Invalid file content.")

            if not file_path.endswith(".py"):
                raise SandboxWorkspaceError(
                    "Only Python files are allowed."
                )

            if required_prefix and not file_path.startswith(required_prefix):
                raise SandboxWorkspaceError(
                    "Generated tests must be inside tests/."
                )

            parts = file_path.split("/")

            if (
                not file_path
                or len(file_path) > 1000
                or file_path.startswith("/")
                or "\\" in file_path
                or "\x00" in file_path
                or ":" in file_path
                or any(part in {"", ".", ".."} for part in parts)
                or any(part.startswith(".") for part in parts)
                or any(part.endswith((" ", ".")) for part in parts)
            ):
                raise SandboxWorkspaceError(
                    "Unsafe workspace file path."
                )

            normalized_path = PurePosixPath(
                file_path
            ).as_posix().casefold()

            if normalized_path in seen_paths:
                raise SandboxWorkspaceError(
                    "Duplicate workspace file path."
                )

            seen_paths.add(normalized_path)

            content_size = len(content.encode("utf-8"))

            if content_size > max_size:
                raise SandboxWorkspaceError(
                    "Workspace file exceeds the size limit."
                )

            workspace_path = (
                file_path[len(required_prefix):]
                if required_prefix
                else file_path
            )

            validated.append((workspace_path, content))

        return validated

    @staticmethod
    def _write_files(
        base_path: Path,
        files: list[tuple[str, str]],
    ) -> None:
        """Write files without allowing overwrites or path escapes."""

        resolved_base = base_path.resolve()

        for file_path, content in files:
            target_path = base_path.joinpath(
                *PurePosixPath(file_path).parts
            )

            target_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            resolved_target = target_path.resolve()

            if not resolved_target.is_relative_to(resolved_base):
                raise SandboxWorkspaceError(
                    "Workspace path escapes its allowed directory."
                )

            try:
                with target_path.open("x", encoding="utf-8") as file:
                    file.write(content)
            except FileExistsError as exc:
                raise SandboxWorkspaceError(
                    "Workspace file already exists."
                ) from exc
