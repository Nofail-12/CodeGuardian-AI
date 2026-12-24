
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from google.genai import errors

from app.services.ai_review_prompt import ReviewPrompt

from app.services.gemini_provider import (
    GeminiAuthenticationError,
    GeminiProvider,
    GeminiProviderError,
    GeminiRateLimitError,
    GeminiRequestError,
    GeminiResponseError,
    GeminiUnavailableError,
)

def create_review_prompt():
    """Create a sample review prompt for provider tests."""

    return ReviewPrompt(
        system_instruction="You are CodeGuardian AI. Review code safely.",
        user_content='{"repository": "owner/project", "changed_files": []}',
    )


def test_provider_initializes_successfully():
    with patch(
        "app.services.gemini_provider.get_settings"
    ) as mock_settings, patch(
        "app.services.gemini_provider.genai.Client"
    ) as mock_client:

        mock_settings.return_value.GEMINI_API_KEY = "test-api-key"

        provider = GeminiProvider()

        mock_client.assert_called_once_with(
            api_key="test-api-key"
        )

        assert provider.model_name == "gemini-2.5-flash"


def test_provider_rejects_missing_api_key():
    with patch(
        "app.services.gemini_provider.get_settings"
    ) as mock_settings:

        mock_settings.return_value.GEMINI_API_KEY = None

        with pytest.raises(
            RuntimeError,
            match="GEMINI_API_KEY is not configured.",
        ):
            GeminiProvider()


@pytest.mark.anyio
async def test_generate_review_returns_validated_response(anyio_backend):
    from app.schemas.ai_review import AIReviewResponse

    mock_response = MagicMock()
    mock_response.text = (
        '{"summary": "No issues found.", "findings": []}'
    )

    with patch(
        "app.services.gemini_provider.get_settings"
    ) as mock_settings, patch(
        "app.services.gemini_provider.genai.Client"
    ) as mock_client:

        mock_settings.return_value.GEMINI_API_KEY = "test-api-key"

        mock_instance = mock_client.return_value
        mock_instance.aio.models.generate_content = AsyncMock(
            return_value=mock_response
        )

        provider = GeminiProvider()

        result = await provider.generate_review(
            create_review_prompt()
        )

        assert isinstance(result, AIReviewResponse)
        assert result.summary == "No issues found."
        assert result.findings == []

        mock_instance.aio.models.generate_content.assert_awaited_once()
        call_kwargs = (
            mock_instance.aio.models.generate_content.await_args.kwargs
        )

        assert call_kwargs["contents"] == (
            '{"repository": "owner/project", "changed_files": []}'
        )

        assert (
            call_kwargs["config"].system_instruction
            == "You are CodeGuardian AI. Review code safely."
        )


def create_provider(mock_response=None, side_effect=None):
    """Create a Gemini provider with a mocked SDK client."""

    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(
        return_value=mock_response,
        side_effect=side_effect,
    )

    with patch(
        "app.services.gemini_provider.get_settings"
    ) as mock_settings:
        mock_settings.return_value.GEMINI_API_KEY = "test-api-key"

        with patch(
            "app.services.gemini_provider.genai.Client",
            return_value=mock_client,
        ):
            provider = GeminiProvider()

    return provider


@pytest.mark.anyio
@pytest.mark.parametrize("status_code", [401, 403])
async def test_authentication_errors(status_code):
    provider = create_provider(
        side_effect=errors.ClientError(status_code, {})
    )

    with pytest.raises(GeminiAuthenticationError):
        await provider.generate_review(create_review_prompt())


@pytest.mark.anyio
async def test_rate_limit_error():
    provider = create_provider(
        side_effect=errors.ClientError(429, {})
    )

    with pytest.raises(GeminiRateLimitError):
        await provider.generate_review(create_review_prompt())


@pytest.mark.anyio
async def test_invalid_request_error():
    provider = create_provider(
        side_effect=errors.ClientError(400, {})
    )

    with pytest.raises(GeminiRequestError):
        await provider.generate_review(create_review_prompt())


@pytest.mark.anyio
async def test_server_error():
    provider = create_provider(
        side_effect=errors.ServerError(500, {})
    )

    with pytest.raises(GeminiUnavailableError):
        await provider.generate_review(create_review_prompt())


@pytest.mark.anyio
async def test_network_error():
    provider = create_provider(
        side_effect=httpx.ConnectError("Connection failed")
    )

    with pytest.raises(GeminiUnavailableError):
        await provider.generate_review(create_review_prompt())


@pytest.mark.anyio
async def test_empty_response():
    mock_response = MagicMock()
    mock_response.text = None

    provider = create_provider(mock_response=mock_response)

    with pytest.raises(GeminiResponseError):
        await provider.generate_review(create_review_prompt())


@pytest.mark.anyio
async def test_invalid_json_response():
    mock_response = MagicMock()
    mock_response.text = "{invalid json"

    provider = create_provider(mock_response=mock_response)

    with pytest.raises(GeminiResponseError):
        await provider.generate_review(create_review_prompt())


@pytest.mark.anyio
async def test_unexpected_api_error():
    provider = create_provider(
        side_effect=errors.APIError(418, {})
    )

    with pytest.raises(GeminiProviderError):
        await provider.generate_review(create_review_prompt())

