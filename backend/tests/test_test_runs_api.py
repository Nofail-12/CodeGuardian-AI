
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.main import app

from app.schemas.test_execution_report import (
    TestCaseReport,
    TestExecutionReport,
)


@pytest.fixture
def client():
    def override_get_db():
        yield None

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def authenticated_client():
    user = SimpleNamespace(id=uuid4())

    def override_get_db():
        yield None

    def override_get_current_user():
        return user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = (
        override_get_current_user
    )

    with TestClient(app) as test_client:
        yield test_client, user

    app.dependency_overrides.clear()


def create_test_run(review_id, status="passed"):
    now = datetime.now(timezone.utc)

    return SimpleNamespace(
        id=uuid4(),
        code_review_id=review_id,
        status=status,
        exit_code=0 if status == "passed" else 1,
        execution_summary="1 passed in 0.05s",
        started_at=now,
        completed_at=now,
        created_at=now,
    )


def test_get_test_runs_requires_authentication(client):
    response = client.get(
        f"/api/v1/reviews/{uuid4()}/test-runs"
    )

    assert response.status_code == 401


def test_get_test_runs_success(authenticated_client):
    client, user = authenticated_client

    review_id = uuid4()
    connection = SimpleNamespace(id=uuid4())

    test_runs = [
        create_test_run(review_id),
        create_test_run(review_id, status="failed"),
    ]

    test_runs[0].report = TestExecutionReport(
        total_tests=1,
        passed=1,
        duration_seconds=0.12,
        tests=[
            TestCaseReport(
                node_id="tests/test_example.py::test_example",
                outcome="passed",
                duration_seconds=0.12,
            )
        ],
    )

    test_runs[1].report = None

    with (
        patch(
            "app.api.v1.endpoints.reviews.GitHubOAuthConnectionRepository"
        ) as mock_connection_repository,
        patch(
            "app.api.v1.endpoints.reviews.CodeReviewRepository"
        ) as mock_review_repository,
        patch(
            "app.api.v1.endpoints.reviews.TestRunRepository"
        ) as mock_test_run_repository,
    ):
        mock_connection_repository.return_value.get_by_user_id.return_value = (
            connection
        )

        mock_review_repository.return_value.get_by_id_and_connection_id.return_value = (
            SimpleNamespace(id=review_id)
        )

        mock_test_run_repository.return_value.get_by_code_review_id.return_value = (
            test_runs
        )

        response = client.get(
            f"/api/v1/reviews/{review_id}/test-runs"
        )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 2
    assert data[0]["id"] == str(test_runs[0].id)
    assert data[0]["status"] == "passed"
    assert data[1]["id"] == str(test_runs[1].id)
    assert data[1]["status"] == "failed"
    assert data[0]["report"]["total_tests"] == 1
    assert data[0]["report"]["passed"] == 1
    assert data[0]["report"]["tests"][0]["outcome"] == "passed"

    # Older test runs without structured reports remain compatible.
    assert data[1]["report"] is None

    mock_connection_repository.return_value.get_by_user_id.assert_called_once_with(
        user.id
    )

    mock_review_repository.return_value.get_by_id_and_connection_id.assert_called_once_with(
        review_id=review_id,
        connection_id=connection.id,
    )

    mock_test_run_repository.return_value.get_by_code_review_id.assert_called_once_with(
        review_id
    )


def test_get_test_runs_returns_404_without_github_connection(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.GitHubOAuthConnectionRepository"
    ) as mock_repository:
        mock_repository.return_value.get_by_user_id.return_value = None

        response = client.get(
            f"/api/v1/reviews/{uuid4()}/test-runs"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Code review not found."


def test_get_test_runs_returns_404_for_unowned_review(
    authenticated_client,
):
    client, _ = authenticated_client

    connection = SimpleNamespace(id=uuid4())
    review_id = uuid4()

    with (
        patch(
            "app.api.v1.endpoints.reviews.GitHubOAuthConnectionRepository"
        ) as mock_connection_repository,
        patch(
            "app.api.v1.endpoints.reviews.CodeReviewRepository"
        ) as mock_review_repository,
        patch(
            "app.api.v1.endpoints.reviews.TestRunRepository"
        ) as mock_test_run_repository,
    ):
        mock_connection_repository.return_value.get_by_user_id.return_value = (
            connection
        )

        mock_review_repository.return_value.get_by_id_and_connection_id.return_value = (
            None
        )

        response = client.get(
            f"/api/v1/reviews/{review_id}/test-runs"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Code review not found."

    mock_test_run_repository.return_value.get_by_code_review_id.assert_not_called()
