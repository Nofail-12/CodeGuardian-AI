
from uuid import uuid4

import pytest

from app.core.database import SessionLocal
from app.models.user import User
from app.models.github_oauth_connection import GitHubOAuthConnection
from app.repositories.repository_repository import RepositoryRepository
from app.repositories.pull_request_repository import PullRequestRepository
from app.repositories.code_review_repository import CodeReviewRepository


@pytest.fixture
def db():
    session = SessionLocal()

    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def setup_pull_request(db):
    user = User(
        github_user_id=uuid4().int % 2_000_000_000,
        github_username=f"review_test_{uuid4().hex[:12]}",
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

    return PullRequestRepository(db).create(
        github_pr_id=uuid4().int % 2_000_000_000,
        pr_number=1,
        title="Add authentication",
        state="open",
        head_sha="head_123",
        base_sha="base_123",
        repository_id=repository.id,
    )


def test_create_code_review(db, setup_pull_request):
    reviewed_sha = "a" * 40

    review = CodeReviewRepository(db).create(
        pull_request_id=setup_pull_request.id,
        reviewed_head_sha=reviewed_sha,
    )

    assert review.pull_request_id == setup_pull_request.id
    assert review.status == "pending"
    assert review.reviewed_head_sha == reviewed_sha


def test_get_code_review_by_id(db, setup_pull_request):
    repository = CodeReviewRepository(db)

    review = repository.create(
        pull_request_id=setup_pull_request.id,
    )

    result = repository.get_by_id(review.id)

    assert result is not None
    assert result.id == review.id


def test_get_by_pull_request_id(db, setup_pull_request):
    repository = CodeReviewRepository(db)

    first_review = repository.create(
        pull_request_id=setup_pull_request.id,
    )

    second_review = repository.create(
        pull_request_id=setup_pull_request.id,
    )

    result = repository.get_by_pull_request_id(
        setup_pull_request.id
    )

    assert len(result) == 2
    assert {review.id for review in result} == {
        first_review.id,
        second_review.id,
    }


def test_update_code_review(db, setup_pull_request):
    repository = CodeReviewRepository(db)

    review = repository.create(
        pull_request_id=setup_pull_request.id,
    )

    result = repository.update(
        review,
        status="completed",
        summary="Review completed successfully.",
        model_name="gemini-2.5-flash",
    )

    assert result.status == "completed"
    assert result.summary == "Review completed successfully."
    assert result.model_name == "gemini-2.5-flash"


def test_update_rejects_disallowed_field(db, setup_pull_request):
    repository = CodeReviewRepository(db)

    review = repository.create(
        pull_request_id=setup_pull_request.id,
    )

    with pytest.raises(ValueError):
        repository.update(
            review,
            pull_request_id=uuid4(),
        )

def test_get_by_connection_id(db, setup_pull_request):
    repository = CodeReviewRepository(db)

    first_review = repository.create(
        pull_request_id=setup_pull_request.id,
    )

    second_review = repository.create(
        pull_request_id=setup_pull_request.id,
    )

    result = repository.get_by_connection_id(
        connection_id=(
            setup_pull_request.repository.github_oauth_connection_id
        ),
    )

    assert len(result) == 2
    assert {review.id for review in result} == {
        first_review.id,
        second_review.id,
    }


def test_get_by_connection_id_returns_empty_for_unknown_connection(db):
    result = CodeReviewRepository(db).get_by_connection_id(
        connection_id=uuid4(),
    )

    assert result == []


def test_get_by_connection_id_respects_limit(db, setup_pull_request):
    repository = CodeReviewRepository(db)

    for _ in range(3):
        repository.create(
            pull_request_id=setup_pull_request.id,
        )

    result = repository.get_by_connection_id(
        connection_id=(
            setup_pull_request.repository.github_oauth_connection_id
        ),
        limit=2,
    )

    assert len(result) == 2