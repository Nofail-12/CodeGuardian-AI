
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.github_token_encryption import decrypt_github_token
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.repositories.pull_request_repository import PullRequestRepository
from app.services.github_oauth_service import GitHubOAuthService


class PullRequestDiffService:
    """Retrieve changed files for an authenticated user's pull request."""

    def __init__(self, db: Session):
        self.db = db
        self.connection_repository = GitHubOAuthConnectionRepository(db)
        self.pull_request_repository = PullRequestRepository(db)

    async def get_pull_request_diff(
        self,
        user_id: UUID,
        pull_request_id: UUID,
    ) -> dict:
        """Retrieve the changed files and diff metadata for a pull request."""

        connection = self.connection_repository.get_by_user_id(user_id)

        if connection is None:
            raise ValueError("GitHub OAuth connection not found.")

        pull_request = (
            self.pull_request_repository.get_by_id_and_connection_id(
                pull_request_id=pull_request_id,
                connection_id=connection.id,
            )
        )

        if pull_request is None:
            raise ValueError(
                "Pull request not found or access denied."
            )

        repository = pull_request.repository

        if repository is None:
            raise ValueError("Pull request repository not found.")

        parts = repository.full_name.split("/", 1)

        if len(parts) != 2 or not all(parts):
            raise ValueError("Stored repository name is invalid.")

        owner, repo_name = parts

        github_token = decrypt_github_token(
            connection.encrypted_access_token
        )

        # Fetch the current PR revision before retrieving its files.
        initial_metadata = await GitHubOAuthService.get_pull_request(
            access_token=github_token,
            owner=owner,
            repo=repo_name,
            pull_number=pull_request.pr_number,
        )

        initial_head_sha = initial_metadata["head_sha"]

        github_files = await GitHubOAuthService.get_pull_request_files(
            access_token=github_token,
            owner=owner,
            repo=repo_name,
            pull_number=pull_request.pr_number,
        )

        # Verify that the PR did not change while retrieving its files.
        final_metadata = await GitHubOAuthService.get_pull_request(
            access_token=github_token,
            owner=owner,
            repo=repo_name,
            pull_number=pull_request.pr_number,
        )

        if (
            final_metadata["head_sha"] != initial_head_sha
            or final_metadata["base_sha"] != initial_metadata["base_sha"]
        ):
            raise ValueError(
                "Pull request changed during diff retrieval. "
                "Please retry the review."
            )

        changed_files = []

        for file in github_files:
            filename = file.get("filename")
            file_status = file.get("status")
            additions = file.get("additions")
            deletions = file.get("deletions")
            changes = file.get("changes")
            patch = file.get("patch")

            if (
                not isinstance(filename, str)
                or not filename.strip()
                or file_status not in (
                    "added",
                    "removed",
                    "modified",
                    "renamed",
                    "copied",
                    "changed",
                    "unchanged",
                )
                or not isinstance(additions, int)
                or isinstance(additions, bool)
                or not isinstance(deletions, int)
                or isinstance(deletions, bool)
                or not isinstance(changes, int)
                or isinstance(changes, bool)
                or additions < 0
                or deletions < 0
                or changes < 0
            ):
                raise ValueError(
                    "GitHub returned invalid pull request file data."
                )

            changed_files.append(
                {
                    "filename": filename,
                    "status": file_status,
                    "additions": additions,
                    "deletions": deletions,
                    "changes": changes,
                    "patch": patch if isinstance(patch, str) else None,
                }
            )

        return {
            "pull_request_id": str(pull_request.id),
            "pr_number": pull_request.pr_number,
            "title": pull_request.title,
            "repository": repository.full_name,
            "head_sha": initial_metadata["head_sha"],
            "base_sha": initial_metadata["base_sha"],
            "total_files": len(changed_files),
            "total_additions": sum(
                file["additions"] for file in changed_files
            ),
            "total_deletions": sum(
                file["deletions"] for file in changed_files
            ),
            "files": changed_files,
        }
