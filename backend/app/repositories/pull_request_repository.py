
from uuid import UUID

from app.models.repository import Repository

from sqlalchemy.orm import Session

from app.models.pull_request import PullRequest


class PullRequestRepository:
    """Database operations for GitHub pull requests."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_github_id(
        self,
        github_pr_id: int,
    ) -> PullRequest | None:
        return (
            self.db.query(PullRequest)
            .filter(PullRequest.github_pr_id == github_pr_id)
            .first()
        )

    def get_by_repository_id(
        self,
        repository_id: UUID,
    ) -> list[PullRequest]:
        return (
            self.db.query(PullRequest)
            .filter(PullRequest.repository_id == repository_id)
            .order_by(PullRequest.pr_number.desc())
            .all()
        )

    def create(
        self,
        github_pr_id: int,
        pr_number: int,
        title: str,
        state: str,
        head_sha: str,
        base_sha: str,
        repository_id: UUID,
    ) -> PullRequest:
        pull_request = PullRequest(
            github_pr_id=github_pr_id,
            pr_number=pr_number,
            title=title,
            state=state,
            head_sha=head_sha,
            base_sha=base_sha,
            repository_id=repository_id,
        )

        self.db.add(pull_request)
        self.db.flush()

        return pull_request

    def update(
        self,
        pull_request: PullRequest,
        title: str,
        state: str,
        head_sha: str,
        base_sha: str,
    ) -> PullRequest:
        pull_request.title = title
        pull_request.state = state
        pull_request.head_sha = head_sha
        pull_request.base_sha = base_sha

        self.db.flush()

        return pull_request

    def get_by_id_and_connection_id(
        self,
        pull_request_id: UUID,
        connection_id: UUID,
    ) -> PullRequest | None:
        return (
            self.db.query(PullRequest)
            .join(
             Repository,
             PullRequest.repository_id == Repository.id,
            )
            .filter(
                PullRequest.id == pull_request_id,
                Repository.github_oauth_connection_id == connection_id,
            )
            .first()
        )
