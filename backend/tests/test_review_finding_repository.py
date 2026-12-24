
from uuid import uuid4

import pytest

from app.core.database import SessionLocal
from app.repositories.code_review_repository import CodeReviewRepository
from app.repositories.review_finding_repository import ReviewFindingRepository
from app.models.user import User
from app.models.github_oauth_connection import GitHubOAuthConnection
from app.repositories.repository_repository import RepositoryRepository
from app.repositories.pull_request_repository import PullRequestRepository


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
        github_username=f"finding_test_{uuid4().hex[:12]}",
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


def test_create_review_finding(db, setup_code_review):
    finding = ReviewFindingRepository(db).create(
        code_review_id=setup_code_review.id,
        category="security",
        severity="high",
        title="Missing authorization check",
        description="The endpoint does not verify user ownership.",
        file_path="app/api/routes.py",
        start_line=25,
    )

    assert finding.code_review_id == setup_code_review.id
    assert finding.category == "security"
    assert finding.severity == "high"
    assert finding.start_line == 25


def test_get_finding_by_id(db, setup_code_review):
    repository = ReviewFindingRepository(db)

    finding = repository.create(
        code_review_id=setup_code_review.id,
        category="bug",
        severity="medium",
        title="Incorrect calculation",
        description="The calculation produces an incorrect result.",
        file_path="app/services/example.py",
        start_line=10,
    )

    result = repository.get_by_id(finding.id)

    assert result is not None
    assert result.id == finding.id


def test_get_by_code_review_id_orders_by_line(db, setup_code_review):
    repository = ReviewFindingRepository(db)

    repository.create(
        code_review_id=setup_code_review.id,
        category="bug",
        severity="low",
        title="Finding at line 30",
        description="Example finding.",
        file_path="app/example.py",
        start_line=30,
    )

    repository.create(
        code_review_id=setup_code_review.id,
        category="security",
        severity="high",
        title="Finding at line 10",
        description="Example security finding.",
        file_path="app/example.py",
        start_line=10,
    )

    result = repository.get_by_code_review_id(
        setup_code_review.id
    )

    assert len(result) == 2
    assert result[0].start_line == 10
    assert result[1].start_line == 30


def test_create_many_review_findings(db, setup_code_review):
    repository = ReviewFindingRepository(db)

    findings = [
        {
            "category": "bug",
            "severity": "medium",
            "title": "Incorrect condition",
            "description": "The condition is incorrect.",
            "file_path": "app/example.py",
            "start_line": 12,
        },
        {
            "category": "performance",
            "severity": "low",
            "title": "Repeated calculation",
            "description": "The calculation is unnecessarily repeated.",
            "file_path": "app/example.py",
            "start_line": 20,
        },
    ]

    result = repository.create_many(
        code_review_id=setup_code_review.id,
        findings=findings,
    )

    assert len(result) == 2
    assert result[0].category == "bug"
    assert result[1].category == "performance"
