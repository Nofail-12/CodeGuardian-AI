from uuid import uuid4
from unittest.mock import MagicMock

import pytest
from datetime import datetime, timezone

from app.models.github_review_publication import GitHubReviewPublication
from app.repositories.github_review_publication_repository import (
    GitHubReviewPublicationRepository,
)


@pytest.fixture
def repository():
    return GitHubReviewPublicationRepository(MagicMock())


def test_get_by_code_review_id(repository):
    code_review_id = uuid4()
    publication = GitHubReviewPublication(
        code_review_id=code_review_id,
        reviewed_head_sha="a" * 40,
        request_hash="b" * 64,
    )

    repository.db.scalar.return_value = publication

    result = repository.get_by_code_review_id(code_review_id)

    assert result is publication
    repository.db.scalar.assert_called_once()


def test_get_by_code_review_id_returns_none(repository):
    repository.db.scalar.return_value = None

    result = repository.get_by_code_review_id(uuid4())

    assert result is None


def test_get_by_id(repository):
    publication_id = uuid4()
    publication = GitHubReviewPublication(
        code_review_id=uuid4(),
        reviewed_head_sha="a" * 40,
        request_hash="b" * 64,
    )

    repository.db.get.return_value = publication

    result = repository.get_by_id(publication_id)

    assert result is publication
    repository.db.get.assert_called_once_with(
        GitHubReviewPublication,
        publication_id,
    )


def test_create_publication(repository):
    code_review_id = uuid4()

    result = repository.create(
        code_review_id=code_review_id,
        reviewed_head_sha="a" * 40,
        request_hash="b" * 64,
    )

    repository.db.add.assert_called_once()
    repository.db.flush.assert_called_once()

    assert isinstance(result, GitHubReviewPublication)
    assert result.code_review_id == code_review_id
    assert result.reviewed_head_sha == "a" * 40
    assert result.request_hash == "b" * 64
    assert result.status == "pending"
    assert result.attempt_count == 0


def test_update_publication(repository):
    publication = GitHubReviewPublication(
        code_review_id=uuid4(),
        reviewed_head_sha="a" * 40,
        request_hash="b" * 64,
    )

    result = repository.update(
        publication,
        status="publishing",
        attempt_count=1,
    )

    assert result is publication
    assert publication.status == "publishing"
    assert publication.attempt_count == 1
    repository.db.flush.assert_called_once()


def test_update_rejects_unsupported_fields(repository):
    publication = GitHubReviewPublication(
        code_review_id=uuid4(),
        reviewed_head_sha="a" * 40,
        request_hash="b" * 64,
    )

    with pytest.raises(
        ValueError,
        match="Unsupported publication fields",
    ):
        repository.update(
            publication,
            request_hash="c" * 64,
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
    started_at = datetime.now(timezone.utc)

    result_mock = MagicMock()
    result_mock.rowcount = 0
    repository.db.execute.return_value = result_mock

    result = repository.claim_for_publishing(
        publication_id,
        submission_started_at=started_at,
    )

    assert result is False
    repository.db.execute.assert_called_once()
    repository.db.flush.assert_called_once()