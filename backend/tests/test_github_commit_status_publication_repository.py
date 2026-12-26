
from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.models.github_commit_status_publication import (
    GitHubCommitStatusPublication,
)
from app.repositories.github_commit_status_publication_repository import (
    GitHubCommitStatusPublicationRepository,
)


@pytest.fixture
def repository():
    return GitHubCommitStatusPublicationRepository(MagicMock())


@pytest.fixture
def publication_data():
    return {
        "code_review_id": uuid4(),
        "reviewed_head_sha": "a" * 40,
        "context": "codeguardian/ai-review",
        "published_state": "success",
        "description": "AI review completed successfully",
        "target_url": None,
        "request_hash": "b" * 64,
    }


def test_get_by_request(repository, publication_data):
    publication = GitHubCommitStatusPublication(**publication_data)
    repository.db.scalar.return_value = publication

    result = repository.get_by_request(
        code_review_id=publication_data["code_review_id"],
        reviewed_head_sha=publication_data["reviewed_head_sha"],
        context=publication_data["context"],
        published_state=publication_data["published_state"],
        request_hash=publication_data["request_hash"],
    )

    assert result is publication
    repository.db.scalar.assert_called_once()


def test_get_by_request_returns_none(repository, publication_data):
    repository.db.scalar.return_value = None

    result = repository.get_by_request(
        code_review_id=publication_data["code_review_id"],
        reviewed_head_sha=publication_data["reviewed_head_sha"],
        context=publication_data["context"],
        published_state=publication_data["published_state"],
        request_hash=publication_data["request_hash"],
    )

    assert result is None


def test_get_by_id(repository):
    publication_id = uuid4()
    publication = MagicMock()

    repository.db.get.return_value = publication

    result = repository.get_by_id(publication_id)

    assert result is publication
    repository.db.get.assert_called_once_with(
        GitHubCommitStatusPublication,
        publication_id,
    )


def test_get_latest_for_review(repository):
    review_id = uuid4()
    publication = MagicMock()

    repository.db.scalar.return_value = publication

    result = repository.get_latest_for_review(review_id)

    assert result is publication
    statement = repository.db.scalar.call_args.args[0]
    compiled = str(
        statement.compile(compile_kwargs={"literal_binds": True})
    )

    assert review_id.hex in compiled
    assert "ORDER BY" in compiled
    assert "LIMIT" in compiled


def test_create_publication(repository, publication_data):
    result = repository.create(**publication_data)

    repository.db.add.assert_called_once()
    repository.db.flush.assert_called_once()

    assert isinstance(result, GitHubCommitStatusPublication)

    for field, value in publication_data.items():
        assert getattr(result, field) == value

    assert result.status == "pending"
    assert result.attempt_count == 0


def test_update_publication(repository, publication_data):
    publication = GitHubCommitStatusPublication(**publication_data)

    result = repository.update(
        publication,
        status="submitted",
        github_status_id=12345,
        attempt_count=1,
    )

    assert result is publication
    assert publication.status == "submitted"
    assert publication.github_status_id == 12345
    assert publication.attempt_count == 1
    repository.db.flush.assert_called_once()


def test_update_rejects_unsupported_fields(repository, publication_data):
    publication = GitHubCommitStatusPublication(**publication_data)

    with pytest.raises(
        ValueError,
        match="Unsupported publication fields",
    ):
        repository.update(
            publication,
            published_state="failure",
        )

    repository.db.flush.assert_not_called()


def test_claim_for_publishing_succeeds(repository):
    publication_id = uuid4()
    started_at = datetime.now(timezone.utc)

    result_mock = MagicMock()
    result_mock.rowcount = 1
    repository.db.execute.return_value = result_mock

    result = repository.claim_for_publishing(
        publication_id,
        submission_started_at=started_at,
    )

    assert result is True
    repository.db.execute.assert_called_once()
    repository.db.flush.assert_called_once()


def test_claim_for_publishing_fails_if_already_claimed(repository):
    publication_id = uuid4()

    result_mock = MagicMock()
    result_mock.rowcount = 0
    repository.db.execute.return_value = result_mock

    result = repository.claim_for_publishing(
        publication_id,
        submission_started_at=datetime.now(timezone.utc),
    )

    assert result is False


def test_claim_for_publishing_only_targets_pending_publication(
    repository,
):
    publication_id = uuid4()

    result_mock = MagicMock()
    result_mock.rowcount = 1
    repository.db.execute.return_value = result_mock

    repository.claim_for_publishing(
        publication_id,
        submission_started_at=datetime.now(timezone.utc),
    )

    statement = repository.db.execute.call_args.args[0]
    compiled = str(
        statement.compile(compile_kwargs={"literal_binds": True})
    )

    assert publication_id.hex in compiled
    assert "pending" in compiled
