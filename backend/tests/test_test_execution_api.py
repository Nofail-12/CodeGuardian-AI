
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.main import app
from app.services.test_execution_service import (
    TestExecutionAccessError,
    TestExecutionServiceError,
    TestExecutionValidationError,
)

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


def create_test_run(review_id):
    return SimpleNamespace(
        id=uuid4(),
        code_review_id=review_id,
        status="passed",
        exit_code=0,
        execution_summary="1 passed in 0.05s",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
    )


def test_execute_tests_requires_authentication(client):
    response = client.post(
        f"/api/v1/reviews/{uuid4()}/execute-tests"
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_execute_tests_success(authenticated_client):
    client, user = authenticated_client
    review_id = uuid4()
    test_run = create_test_run(review_id)

    with patch(
        "app.api.v1.endpoints.reviews.TestExecutionService"
    ) as mock_service:
        mock_service.return_value.execute_tests = AsyncMock(
            return_value=test_run
        )

        response = client.post(
            f"/api/v1/reviews/{review_id}/execute-tests"
        )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] == str(test_run.id)
    assert data["code_review_id"] == str(review_id)
    assert data["status"] == "passed"
    assert data["exit_code"] == 0
    assert data["execution_summary"] == "1 passed in 0.05s"

    mock_service.return_value.execute_tests.assert_awaited_once_with(
        user_id=user.id,
        review_id=review_id,
    )


def test_execute_tests_returns_structured_report(authenticated_client):
    client, _ = authenticated_client
    review_id = uuid4()
    test_run = create_test_run(review_id)

    test_run.report = TestExecutionReport(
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

    with patch(
        "app.api.v1.endpoints.reviews.TestExecutionService"
    ) as mock_service:
        mock_service.return_value.execute_tests = AsyncMock(
            return_value=test_run
        )

        response = client.post(
            f"/api/v1/reviews/{review_id}/execute-tests"
        )

    assert response.status_code == 201

    data = response.json()

    assert data["report"]["total_tests"] == 1
    assert data["report"]["passed"] == 1
    assert data["report"]["tests"][0]["outcome"] == "passed"
    assert data["report"]["tests"][0]["node_id"] == (
        "tests/test_example.py::test_example"
    )


def test_execute_tests_returns_404_for_access_denied(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.TestExecutionService"
    ) as mock_service:
        mock_service.return_value.execute_tests = AsyncMock(
            side_effect=TestExecutionAccessError(
                "Code review not found or access denied."
            )
        )

        response = client.post(
            f"/api/v1/reviews/{uuid4()}/execute-tests"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Code review not found or access denied."
    )


def test_execute_tests_returns_422_for_validation_failure(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.TestExecutionService"
    ) as mock_service:
        mock_service.return_value.execute_tests = AsyncMock(
            side_effect=TestExecutionValidationError(
                "Generated tests failed validation."
            )
        )

        response = client.post(
            f"/api/v1/reviews/{uuid4()}/execute-tests"
        )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Generated tests failed safety validation."
    )


def test_execute_tests_returns_422_for_execution_failure(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.TestExecutionService"
    ) as mock_service:
        mock_service.return_value.execute_tests = AsyncMock(
            side_effect=TestExecutionServiceError(
                "Test execution failed unexpectedly."
            )
        )

        response = client.post(
            f"/api/v1/reviews/{uuid4()}/execute-tests"
        )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Test execution failed unexpectedly."
    )
