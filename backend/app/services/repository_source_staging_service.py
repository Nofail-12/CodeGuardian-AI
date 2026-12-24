
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.github_token_encryption import decrypt_github_token
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.repositories.pull_request_repository import PullRequestRepository
from app.services.github_oauth_service import GitHubOAuthService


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

    def __init__(self, db: Session):
        self.db = db
        self.connection_repository = GitHubOAuthConnectionRepository(db)
        self.pull_request_repository = PullRequestRepository(db)

    async def get_repository_source(
        self,
        user_id: UUID,
        pull_request_id: UUID,
    ) -> dict:
        """Retrieve validated source files at the PR head commit."""

        connection = self.connection_repository.get_by_user_id(user_id)

        if connection is None:
            raise RepositorySourceStagingError(
                "GitHub OAuth connection not found."
            )

        pull_request = (
            self.pull_request_repository.get_by_id_and_connection_id(
                pull_request_id=pull_request_id,
                connection_id=connection.id,
            )
        )

        if pull_request is None:
            raise RepositorySourceStagingError(
                "Pull request not found or access denied."
            )

        repository = pull_request.repository

        if repository is None:
            raise RepositorySourceStagingError(
                "Pull request repository not found."
            )

        parts = repository.full_name.split("/")

        if len(parts) != 2 or not all(parts):
            raise RepositorySourceStagingError(
                "Stored repository name is invalid."
            )

        owner, repo_name = parts

        if (
            not isinstance(pull_request.head_sha, str)
            or len(pull_request.head_sha) not in (40, 64)
            or any(
                char not in "0123456789abcdefABCDEF"
                for char in pull_request.head_sha
            )
        ):
            raise RepositorySourceStagingError(
                "Pull request contains an invalid head commit SHA."
            )

        try:
            github_token = decrypt_github_token(
                connection.encrypted_access_token
            )

            tree = await GitHubOAuthService.get_repository_git_tree(
                access_token=github_token,
                owner=owner,
                repo=repo_name,
                tree_sha=pull_request.head_sha,
            )

            selected_files = self.select_source_files(tree)

            source_files = []

            for file in selected_files:
                content = await GitHubOAuthService.get_git_blob(
                    access_token=github_token,
                    owner=owner,
                    repo=repo_name,
                    blob_sha=file["sha"],
                )

                if len(content.encode("utf-8")) != file["size"]:
                    raise RepositorySourceStagingError(
                        "Retrieved source file size does not match Git tree."
                    )

                source_files.append(
                    {
                        **file,
                        "content": content,
                    }
                )

        except RepositorySourceStagingError:
            raise
        except Exception as exc:
            raise RepositorySourceStagingError(
                "Unable to retrieve repository source."
            ) from exc

        return {
            "pull_request_id": str(pull_request.id),
            "repository": repository.full_name,
            "head_sha": pull_request.head_sha,
            "total_files": len(source_files),
            "total_size": sum(file["size"] for file in source_files),
            "files": source_files,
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
