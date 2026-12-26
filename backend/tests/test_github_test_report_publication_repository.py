
from uuid import uuid4
from unittest.mock import MagicMock
from datetime import datetime, timezone

import pytest

from app.models.github_test_report_publication import (
    GitHubTestReportPublication,
)
from app.repositories.github_test_report_publication_repository import (
    GitHubTestReportPublicationRepository,
)


@pytest.fixture
def repository():
    return GitHubTestReportPublicationRepository(MagicMock())


def test_get_by_test_run_id(repository):
    test_run_id = uuid4()
    publication = GitHubTestReportPublication(
        test_run_id=test_run_id,
        request_hash="b" * 64,
    )

    repository.db.scalar.return_value = publication

    result = repository.get_by_test_run_id(test_run_id)

    assert result is publication
    repository.db.scalar.assert_called_once()


def test_get_by_test_run_id_returns_none(repository):
    repository.db.scalar.return_value = None

    result = repository.get_by_test_run_id(uuid4())

    assert result is None


def test_get_by_id(repository):
    publication_id = uuid4()
    publication = GitHubTestReportPublication(
        test_run_id=uuid4(),
        request_hash="b" * 64,
    )

    repository.db.get.return_value = publication

    result = repository.get_by_id(publication_id)

    assert result is publication
    repository.db.get.assert_called_once_with(
        GitHubTestReportPublication,
        publication_id,
    )


def test_create_publication(repository):
    test_run_id = uuid4()

    result = repository.create(
        test_run_id=test_run_id,
        request_hash="b" * 64,
    )

    repository.db.add.assert_called_once()
    repository.db.flush.assert_called_once()

    assert isinstance(result, GitHubTestReportPublication)
    assert result.test_run_id == test_run_id
    assert result.request_hash == "b" * 64
    assert result.status == "pending"
    assert result.attempt_count == 0


def test_update_publication(repository):
    publication = GitHubTestReportPublication(
        test_run_id=uuid4(),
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
    publication = GitHubTestReportPublication(
        test_run_id=uuid4(),
        request_hash="b" * 64,
    )

    with pytest.raises(
        ValueError,
        match="Unsupported publication fields",
    ):
        repository.update(
            publication,
            invalid_field="not allowed",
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


def test_claim_for_publishing_only_targets_pending_publication(repository):
    publication_id = uuid4()
    started_at = datetime.now(timezone.utc)

    result_mock = MagicMock()
    result_mock.rowcount = 1
    repository.db.execute.return_value = result_mock

    repository.claim_for_publishing(
        publication_id,
        submission_started_at=started_at,
    )

    statement = repository.db.execute.call_args.args[0]
    compiled = str(statement.compile(compile_kwargs={"literal_binds": True}))

    assert publication_id.hex in compiled
    assert "pending" in compiled



def test_claim_for_updating_succeeds(repository):
    publication_id = uuid4()
    started_at = datetime.now(timezone.utc)
    new_hash = "c" * 64

    result_mock = MagicMock()
    result_mock.rowcount = 1
    repository.db.execute.return_value = result_mock

    result = repository.claim_for_updating(
        publication_id,
        request_hash=new_hash,
        submission_started_at=started_at,
    )

    assert result is True
    repository.db.execute.assert_called_once()
    repository.db.flush.assert_called_once()


def test_claim_for_updating_fails_if_already_claimed(repository):
    publication_id = uuid4()

    result_mock = MagicMock()
    result_mock.rowcount = 0
    repository.db.execute.return_value = result_mock

    result = repository.claim_for_updating(
        publication_id,
        request_hash="c" * 64,
        submission_started_at=datetime.now(timezone.utc),
    )

    assert result is False


def test_claim_for_updating_requires_submitted_status_and_comment_id(
    repository,
):
    publication_id = uuid4()

    result_mock = MagicMock()
    result_mock.rowcount = 1
    repository.db.execute.return_value = result_mock

    repository.claim_for_updating(
        publication_id,
        request_hash="c" * 64,
        submission_started_at=datetime.now(timezone.utc),
    )

    statement = repository.db.execute.call_args.args[0]
    compiled = str(
        statement.compile(
            compile_kwargs={"literal_binds": True}
        )
    )

    assert publication_id.hex in compiled
    assert "submitted" in compiled
    assert "github_comment_id IS NOT NULL" in compiled


def test_update_publication_allows_request_hash(repository):
    publication = GitHubTestReportPublication(
        test_run_id=uuid4(),
        request_hash="b" * 64,
    )

    result = repository.update(
        publication,
        request_hash="c" * 64,
    )

    assert result is publication
    assert publication.request_hash == "c" * 64
    repository.db.flush.assert_called_once()
