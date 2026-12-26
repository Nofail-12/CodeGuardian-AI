
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.main import app
from app.schemas.test_analytics import (
    TestAnalyticsResponse,
    TestStatistics,
)
from app.services.test_analytics_service import (
    TestAnalyticsAccessError,
    TestAnalyticsServiceError,
    TestAnalyticsValidationError,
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


def create_analytics_response(review_id):
    return TestAnalyticsResponse(
        code_review_id=review_id,
        statistics=TestStatistics(
            total_executions=3,
            executions_with_reports=2,
            executions_without_reports=1,
            total_tests=10,
            passed=8,
            failed=2,
            skipped=0,
            errors=0,
            pass_rate_percent=80.0,
            failure_rate_percent=20.0,
        ),
        comparison=None,
        failure_trends=[],
        duration_trends=[],
    )


def test_get_test_analytics_requires_authentication(client):
    response = client.get(
        f"/api/v1/reviews/{uuid4()}/analytics"
    )

    assert response.status_code == 401


def test_get_test_analytics_success_uses_default_limit(
    authenticated_client,
):
    client, user = authenticated_client
    review_id = uuid4()

    analytics = create_analytics_response(review_id)

    with patch(
        "app.api.v1.endpoints.reviews.TestAnalyticsService"
    ) as mock_service:
        mock_service.return_value.get_analytics.return_value = analytics

        response = client.get(
            f"/api/v1/reviews/{review_id}/analytics"
        )

    assert response.status_code == 200

    data = response.json()

    assert data["code_review_id"] == str(review_id)
    assert data["statistics"]["total_executions"] == 3
    assert data["statistics"]["executions_with_reports"] == 2
    assert data["statistics"]["executions_without_reports"] == 1
    assert data["statistics"]["total_tests"] == 10
    assert data["statistics"]["passed"] == 8
    assert data["statistics"]["failed"] == 2
    assert data["statistics"]["pass_rate_percent"] == 80.0
    assert data["statistics"]["failure_rate_percent"] == 20.0

    mock_service.return_value.get_analytics.assert_called_once_with(
        user_id=user.id,
        review_id=review_id,
        limit=30,
    )


def test_get_test_analytics_accepts_custom_limit(
    authenticated_client,
):
    client, user = authenticated_client
    review_id = uuid4()

    analytics = create_analytics_response(review_id)

    with patch(
        "app.api.v1.endpoints.reviews.TestAnalyticsService"
    ) as mock_service:
        mock_service.return_value.get_analytics.return_value = analytics

        response = client.get(
            f"/api/v1/reviews/{review_id}/analytics?limit=50"
        )

    assert response.status_code == 200

    mock_service.return_value.get_analytics.assert_called_once_with(
        user_id=user.id,
        review_id=review_id,
        limit=50,
    )


def test_get_test_analytics_returns_404_for_access_denied(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.TestAnalyticsService"
    ) as mock_service:
        mock_service.return_value.get_analytics.side_effect = (
            TestAnalyticsAccessError("Access denied.")
        )

        response = client.get(
            f"/api/v1/reviews/{uuid4()}/analytics"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Code review not found or access denied."
    )


def test_get_test_analytics_returns_422_for_validation_error(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.TestAnalyticsService"
    ) as mock_service:
        mock_service.return_value.get_analytics.side_effect = (
            TestAnalyticsValidationError("Invalid history limit.")
        )

        response = client.get(
            f"/api/v1/reviews/{uuid4()}/analytics"
        )

    assert response.status_code == 422
    assert response.json()["detail"] == "Invalid history limit."


def test_get_test_analytics_returns_500_for_service_error(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.TestAnalyticsService"
    ) as mock_service:
        mock_service.return_value.get_analytics.side_effect = (
            TestAnalyticsServiceError("Invalid stored report.")
        )

        response = client.get(
            f"/api/v1/reviews/{uuid4()}/analytics"
        )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Unable to calculate test execution analytics."
    )


@pytest.mark.parametrize("limit", [0, -1, 101])
def test_get_test_analytics_rejects_out_of_range_limit(
    authenticated_client,
    limit,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.TestAnalyticsService"
    ) as mock_service:
        response = client.get(
            f"/api/v1/reviews/{uuid4()}/analytics?limit={limit}"
        )

    assert response.status_code == 422
    mock_service.return_value.get_analytics.assert_not_called()
