from uuid import uuid4

import pytest

from app.core.database import SessionLocal
from app.models.user import User
from app.models.github_oauth_connection import GitHubOAuthConnection
from app.repositories.code_review_repository import CodeReviewRepository
from app.repositories.generated_test_repository import GeneratedTestRepository
from app.repositories.pull_request_repository import PullRequestRepository
from app.repositories.repository_repository import RepositoryRepository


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
        github_username=f"generated_test_{uuid4().hex[:12]}",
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


def test_create_generated_test(db, setup_code_review):
    generated_test = GeneratedTestRepository(db).create(
        code_review_id=setup_code_review.id,
        file_path="tests/test_authentication.py",
        test_code="def test_authentication():\n    assert True",
    )

    assert generated_test.code_review_id == setup_code_review.id
    assert generated_test.file_path == "tests/test_authentication.py"
    assert generated_test.status == "generated"


def test_get_generated_test_by_id(db, setup_code_review):
    repository = GeneratedTestRepository(db)

    generated_test = repository.create(
        code_review_id=setup_code_review.id,
        file_path="tests/test_authentication.py",
        test_code="def test_authentication():\n    assert True",
    )

    result = repository.get_by_id(generated_test.id)

    assert result is not None
    assert result.id == generated_test.id


def test_get_by_code_review_id_orders_by_file_path(
    db,
    setup_code_review,
):
    repository = GeneratedTestRepository(db)

    repository.create(
        code_review_id=setup_code_review.id,
        file_path="tests/test_z_auth.py",
        test_code="def test_z():\n    assert True",
    )

    repository.create(
        code_review_id=setup_code_review.id,
        file_path="tests/test_a_auth.py",
        test_code="def test_a():\n    assert True",
    )

    result = repository.get_by_code_review_id(setup_code_review.id)

    assert len(result) == 2
    assert result[0].file_path == "tests/test_a_auth.py"
    assert result[1].file_path == "tests/test_z_auth.py"


def test_create_many_generated_tests(db, setup_code_review):
    repository = GeneratedTestRepository(db)

    tests = [
        {
            "file_path": "tests/test_auth.py",
            "test_code": "def test_auth():\n    assert True",
        },
        {
            "file_path": "tests/test_users.py",
            "test_code": "def test_users():\n    assert True",
        },
    ]

    result = repository.create_many(
        code_review_id=setup_code_review.id,
        tests=tests,
    )

    assert len(result) == 2
    assert result[0].file_path == "tests/test_auth.py"
    assert result[1].file_path == "tests/test_users.py"


def test_delete_generated_test(db, setup_code_review):
    repository = GeneratedTestRepository(db)

    generated_test = repository.create(
        code_review_id=setup_code_review.id,
        file_path="tests/test_auth.py",
        test_code="def test_auth():\n    assert True",
    )

    generated_test_id = generated_test.id

    repository.delete(generated_test)

    assert repository.get_by_id(generated_test_id) is None


def test_get_by_code_review_id_returns_empty_list(
    db,
    setup_code_review,
):
    result = GeneratedTestRepository(db).get_by_code_review_id(
        setup_code_review.id
    )

    assert result == []