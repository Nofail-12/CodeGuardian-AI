
from app.repositories.test_run_repository import TestRunRepository

from uuid import uuid4

import pytest

from app.core.database import SessionLocal
from app.models.user import User
from app.models.github_oauth_connection import GitHubOAuthConnection
from app.repositories.code_review_repository import CodeReviewRepository
from app.repositories.pull_request_repository import PullRequestRepository
from app.repositories.repository_repository import RepositoryRepository
from app.repositories.test_run_repository import TestRunRepository
from app.repositories.test_analytics_repository import (
    TestRunAnalyticsRepository,
)


@pytest.fixture
def db():
    session = SessionLocal()

    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def setup_code_review(db):
    user = User(
        github_user_id=uuid4().int % 2_000_000_000,
        github_username=f"test_run_{uuid4().hex[:12]}",
    )
    db.add(user)
    db.flush()

    connection = GitHubOAuthConnection(
        user_id=user.id,
        encrypted_access_token="encrypted_test_token",
    )
    db.add(connection)
    db.flush()

    repository = RepositoryRepository(db).create(
        github_repo_id=uuid4().int % 2_000_000_000,
        full_name=f"test-user/repo-{uuid4().hex[:8]}",
        default_branch="main",
        is_private=False,
        connection_id=connection.id,
    )

    pull_request = PullRequestRepository(db).create(
        github_pr_id=uuid4().int % 2_000_000_000,
        pr_number=1,
        title="Add authentication",
        state="open",
        head_sha="head_123",
        base_sha="base_123",
        repository_id=repository.id,
    )

    return CodeReviewRepository(db).create(
        pull_request_id=pull_request.id,
    )


def test_create_test_run(db, setup_code_review):
    repository = TestRunRepository(db)

    test_run = repository.create(
        code_review_id=setup_code_review.id,
    )

    assert test_run.code_review_id == setup_code_review.id
    assert test_run.status == "pending"
    assert test_run.exit_code is None


def test_get_test_run_by_id(db, setup_code_review):
    repository = TestRunRepository(db)

    test_run = repository.create(
        code_review_id=setup_code_review.id,
    )

    result = repository.get_by_id(test_run.id)

    assert result is not None
    assert result.id == test_run.id


def test_get_by_code_review_id_returns_empty_list(
    db,
    setup_code_review,
):
    result = TestRunRepository(db).get_by_code_review_id(
        setup_code_review.id
    )

    assert result == []


def test_update_test_run(db, setup_code_review):
    repository = TestRunRepository(db)

    test_run = repository.create(
        code_review_id=setup_code_review.id,
    )

    updated = repository.update(
        test_run,
        status="passed",
        exit_code=0,
        execution_summary="All tests passed.",
    )

    assert updated.status == "passed"
    assert updated.exit_code == 0
    assert updated.execution_summary == "All tests passed."


def test_get_by_code_review_id_returns_test_runs(
    db,
    setup_code_review,
):
    repository = TestRunRepository(db)

    first = repository.create(
        code_review_id=setup_code_review.id,
    )

    second = repository.create(
        code_review_id=setup_code_review.id,
    )

    result = repository.get_by_code_review_id(
        setup_code_review.id
    )

    assert len(result) == 2
    assert {item.id for item in result} == {
        first.id,
        second.id,
    }

def test_get_recent_runs_returns_empty_list(
    db,
    setup_code_review,
):
    repository = TestRunAnalyticsRepository(db)

    result = repository.get_recent_runs(setup_code_review.id)

    assert result == []


def test_get_recent_runs_uses_default_limit(
    db,
    setup_code_review,
):
    repository = TestRunAnalyticsRepository(db)

    for _ in range(35):
        TestRunRepository(db).create(
            code_review_id=setup_code_review.id,
        )

    result = repository.get_recent_runs(setup_code_review.id)

    assert len(result) == 30


def test_get_recent_runs_respects_custom_limit(
    db,
    setup_code_review,
):
    repository = TestRunAnalyticsRepository(db)

    for _ in range(5):
        TestRunRepository(db).create(
            code_review_id=setup_code_review.id,
        )

    result = repository.get_recent_runs(
        setup_code_review.id,
        limit=2,
    )

    assert len(result) == 2


@pytest.mark.parametrize(
    "limit",
    [0, -1, 101, True, 1.5, "30", None],
)
def test_get_recent_runs_rejects_invalid_limit(
    db,
    setup_code_review,
    limit,
):
    repository = TestRunAnalyticsRepository(db)

    with pytest.raises(ValueError):
        repository.get_recent_runs(
            setup_code_review.id,
            limit=limit,
        )


def test_get_recent_runs_only_returns_requested_review(
    db,
    setup_code_review,
):
    repository = TestRunAnalyticsRepository(db)

    other_user = User(
        github_user_id=uuid4().int % 2_000_000_000,
        github_username=f"other_{uuid4().hex[:12]}",
    )
    db.add(other_user)
    db.flush()

    other_connection = GitHubOAuthConnection(
        user_id=other_user.id,
        encrypted_access_token="encrypted_test_token",
    )
    db.add(other_connection)
    db.flush()

    other_repository = RepositoryRepository(db).create(
        github_repo_id=uuid4().int % 2_000_000_000,
        full_name=f"other-user/repo-{uuid4().hex[:8]}",
        default_branch="main",
        is_private=False,
        connection_id=other_connection.id,
    )

    other_pull_request = PullRequestRepository(db).create(
        github_pr_id=uuid4().int % 2_000_000_000,
        pr_number=1,
        title="Another pull request",
        state="open",
        head_sha="other_head",
        base_sha="other_base",
        repository_id=other_repository.id,
    )

    other_review = CodeReviewRepository(db).create(
        pull_request_id=other_pull_request.id,
    )

    expected = TestRunRepository(db).create(
        code_review_id=setup_code_review.id,
    )
    TestRunRepository(db).create(
        code_review_id=other_review.id,
    )

    result = repository.get_recent_runs(setup_code_review.id)

    assert len(result) == 1
    assert result[0].id == expected.id