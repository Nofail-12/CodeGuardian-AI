
from pathlib import PurePosixPath


class RepositorySourceStagingError(Exception):
    """Raised when repository source cannot be staged safely."""


class RepositorySourceStagingService:
    """Validate and select repository files for sandboxed testing."""

    MAX_TREE_ENTRIES = 500
    MAX_SOURCE_FILES = 100
    MAX_FILE_SIZE = 1_000_000
    MAX_TOTAL_SOURCE_SIZE = 5_000_000

    ALLOWED_MODES = {"100644", "100755"}

    EXCLUDED_DIRECTORIES = {
        ".git",
        ".github",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        "dist",
        "build",
        "coverage",
    }

    EXCLUDED_FILENAMES = {
        ".env",
        ".env.local",
        ".env.production",
        "secrets.py",
        "credentials.py",
    }

    
    @classmethod
    def select_source_files(cls, tree_response: dict) -> list[dict]:
        """Validate a Git tree and select safe Python source files."""

        if not isinstance(tree_response, dict):
            raise RepositorySourceStagingError(
                "Invalid Git tree response."
            )

        if tree_response.get("truncated") is not False:
            raise RepositorySourceStagingError(
                "Git tree is truncated or invalid."
            )

        entries = tree_response.get("tree")

        if not isinstance(entries, list):
            raise RepositorySourceStagingError(
                "Invalid Git tree entries."
            )

        if len(entries) > cls.MAX_TREE_ENTRIES:
            raise RepositorySourceStagingError(
                "Repository contains too many Git tree entries."
            )

        selected_files = []
        total_size = 0
        seen_paths = set()

        for entry in entries:
            if not isinstance(entry, dict):
                raise RepositorySourceStagingError(
                    "Invalid Git tree entry."
                )

            path = entry.get("path")
            mode = entry.get("mode")
            entry_type = entry.get("type")
            sha = entry.get("sha")

            if not cls._is_safe_path(path):
                raise RepositorySourceStagingError(
                    "Repository contains an unsafe file path."
                )

            normalized_path = path.casefold()

            if normalized_path in seen_paths:
                raise RepositorySourceStagingError(
                    "Repository contains duplicate or conflicting paths."
                )

            seen_paths.add(normalized_path)

            if (
                not isinstance(sha, str)
                or len(sha) not in (40, 64)
                or any(
                    char not in "0123456789abcdefABCDEF"
                    for char in sha
                )
            ):
                raise RepositorySourceStagingError(
                    "Repository contains an invalid Git SHA."
                )

            is_directory = entry_type == "tree" and mode == "040000"
            is_blob = (
                entry_type == "blob"
                and mode in cls.ALLOWED_MODES
            )

            if not is_directory and not is_blob:
                raise RepositorySourceStagingError(
                    "Repository contains an unsupported Git entry."
                )

            parts = path.split("/")

            # Validate size for every blob, including excluded files.
            if is_blob:
                size = entry.get("size")

                if (
                    not isinstance(size, int)
                    or isinstance(size, bool)
                    or size < 0
                ):
                    raise RepositorySourceStagingError(
                        "Repository contains an invalid file size."
                    )

            # Exclude known dependency, build, and environment directories.
            if any(
                part.lower() in cls.EXCLUDED_DIRECTORIES
                for part in parts[:-1]
            ) or (
                is_directory
                and parts[-1].lower() in cls.EXCLUDED_DIRECTORIES
            ):
                continue

            filename = parts[-1].lower()

            if is_blob and (
                filename.startswith(".env")
                or filename in cls.EXCLUDED_FILENAMES
            ):
                continue

            # Reject hidden paths not covered by an explicit exclusion.
            if any(part.startswith(".") for part in parts):
                raise RepositorySourceStagingError(
                    "Repository contains an unsupported hidden path."
                )

            # Directory entries have been validated; they are not downloaded.
            if is_directory:
                continue

            if not path.endswith(".py"):
                continue

            if size > cls.MAX_FILE_SIZE:
                continue

            total_size += size

            if total_size > cls.MAX_TOTAL_SOURCE_SIZE:
                raise RepositorySourceStagingError(
                    "Repository source exceeds the total size limit."
                )

            selected_files.append(
                {
                    "path": path,
                    "sha": sha,
                    "size": size,
                    "mode": mode,
                }
            )

            if len(selected_files) > cls.MAX_SOURCE_FILES:
                raise RepositorySourceStagingError(
                    "Repository contains too many source files."
                )

        return selected_files


    @staticmethod
    def _is_safe_path(path: object) -> bool:
        """Check that a repository path is safe and relative."""

        if not isinstance(path, str) or not path or len(path) > 1000:
            return False

        if "\x00" in path or "\\" in path or ":" in path:
            return False

        if path.startswith("/") or path.endswith("/"):
            return False

        parts = path.split("/")

        if any(part in {"", ".", ".."} for part in parts):
            return False

        return True
