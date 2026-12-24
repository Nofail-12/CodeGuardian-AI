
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
