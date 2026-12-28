
from unittest.mock import AsyncMock, MagicMock, patch

from app.schemas.ai_test_generation import AITestGenerationResponse

from app.services.ai_test_generation_prompt import TestGenerationPrompt

from google.genai import types
import httpx2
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
    _review_response_schema,
    _test_generation_response_schema,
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
        mock_settings.return_value.GEMINI_MODEL = "gemini-test-model"
        mock_settings.return_value.GEMINI_FALLBACK_MODEL = "gemini-fallback-test-model"

        provider = GeminiProvider()

        mock_client.assert_called_once_with(
            api_key="test-api-key"
        )

        assert provider.model_name == "gemini-test-model"
        assert provider.fallback_model == "gemini-fallback-test-model"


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
        mock_settings.return_value.GEMINI_MODEL = "gemini-test-model"
        mock_settings.return_value.GEMINI_FALLBACK_MODEL = (
            "gemini-fallback-test-model"
        )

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
    assert (
        provider.client.aio.models.generate_content.await_count
        == 1
    )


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

    with patch(
        "app.services.gemini_provider.asyncio.sleep",
        new_callable=AsyncMock,
    ):
        with pytest.raises(GeminiUnavailableError):
            await provider.generate_review(create_review_prompt())


@pytest.mark.anyio
async def test_network_error():
    provider = create_provider(
        side_effect=httpx2.ConnectError("Connection failed")
    )

    with patch(
        "app.services.gemini_provider.asyncio.sleep",
        new_callable=AsyncMock,
    ):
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


def create_test_generation_prompt():
    """Create a sample test-generation prompt."""

    return TestGenerationPrompt(
        system_instruction=(
            "You are CodeGuardian AI. Generate safe pytest tests."
        ),
        user_content=(
            '{"repository": "owner/project", "changed_files": []}'
        ),
    )


@pytest.mark.anyio
async def test_generate_tests_returns_validated_response():
    mock_response = MagicMock()
    mock_response.text = """
    {
        "summary": "Generated authentication tests.",
        "tests": [
            {
                "file_path": "tests/test_auth.py",
                "test_code": "def test_authentication():\\n    assert True"
            }
        ]
    }
    """

    provider = create_provider(mock_response=mock_response)

    result = await provider.generate_tests(
        create_test_generation_prompt()
    )

    assert isinstance(result, AITestGenerationResponse)
    assert result.summary == "Generated authentication tests."
    assert len(result.tests) == 1
    assert result.tests[0].file_path == "tests/test_auth.py"

    call_kwargs = (
        provider.client.aio.models.generate_content.await_args.kwargs
    )

    assert call_kwargs["contents"] == (
        '{"repository": "owner/project", "changed_files": []}'
    )

    assert (
        call_kwargs["config"].system_instruction
        == "You are CodeGuardian AI. Generate safe pytest tests."
    )

    schema = call_kwargs["config"].response_schema

    assert isinstance(schema, types.Schema)
    assert schema.type == types.Type.OBJECT

    assert schema.required == ["summary", "tests"]

    assert schema.properties["summary"].type == types.Type.STRING

    tests_schema = schema.properties["tests"]
    assert tests_schema.type == types.Type.ARRAY

    test_item_schema = tests_schema.items
    assert test_item_schema.type == types.Type.OBJECT
    assert test_item_schema.required == ["file_path", "test_code"]

    assert test_item_schema.properties["file_path"].type == types.Type.STRING
    assert test_item_schema.properties["test_code"].type == types.Type.STRING

@pytest.mark.anyio
@pytest.mark.parametrize("status_code", [401, 403])
async def test_generate_tests_authentication_errors(status_code):
    provider = create_provider(
        side_effect=errors.ClientError(status_code, {})
    )

    with pytest.raises(GeminiAuthenticationError):
        await provider.generate_tests(
            create_test_generation_prompt()
        )
    assert (
        provider.client.aio.models.generate_content.await_count
        == 1
    )


@pytest.mark.anyio
async def test_generate_tests_rate_limit_error():
    provider = create_provider(
        side_effect=errors.ClientError(429, {})
    )

    with pytest.raises(GeminiRateLimitError):
        await provider.generate_tests(
            create_test_generation_prompt()
        )
    assert (
        provider.client.aio.models.generate_content.await_count
        == 1
    )


@pytest.mark.anyio
async def test_generate_tests_invalid_request_error():
    provider = create_provider(
        side_effect=errors.ClientError(400, {})
    )

    with pytest.raises(GeminiRequestError):
        await provider.generate_tests(
            create_test_generation_prompt()
        )


@pytest.mark.anyio
async def test_generate_tests_server_error():
    provider = create_provider(
        side_effect=errors.ServerError(500, {})
    )

    with patch(
        "app.services.gemini_provider.asyncio.sleep",
        new_callable=AsyncMock,
    ):
        with pytest.raises(GeminiUnavailableError):
            await provider.generate_tests(
                create_test_generation_prompt()
            )


@pytest.mark.anyio
async def test_generate_tests_network_error():
    provider = create_provider(
        side_effect=httpx2.ConnectError("Connection failed")
    )

    with patch(
        "app.services.gemini_provider.asyncio.sleep",
        new_callable=AsyncMock,
    ):
        with pytest.raises(GeminiUnavailableError):
            await provider.generate_tests(
                create_test_generation_prompt()
            )


@pytest.mark.anyio
async def test_generate_tests_empty_response():
    mock_response = MagicMock()
    mock_response.text = None

    provider = create_provider(mock_response=mock_response)

    with pytest.raises(GeminiResponseError):
        await provider.generate_tests(
            create_test_generation_prompt()
        )


@pytest.mark.anyio
async def test_generate_tests_invalid_json_response():
    mock_response = MagicMock()
    mock_response.text = "{invalid json"

    provider = create_provider(mock_response=mock_response)

    with pytest.raises(GeminiResponseError):
        await provider.generate_tests(
            create_test_generation_prompt()
        )


@pytest.mark.anyio
async def test_generate_tests_invalid_schema_response():
    mock_response = MagicMock()
    mock_response.text = """
    {
        "summary": "Generated tests.",
        "tests": [
            {
                "file_path": "../app/main.py",
                "test_code": "def test_example():\\n    assert True"
            }
        ]
    }
    """

    provider = create_provider(mock_response=mock_response)

    with pytest.raises(GeminiResponseError):
        await provider.generate_tests(
            create_test_generation_prompt()
        )


@pytest.mark.anyio
async def test_generate_tests_unexpected_api_error():
    provider = create_provider(
        side_effect=errors.APIError(418, {})
    )

    with pytest.raises(GeminiProviderError):
        await provider.generate_tests(
            create_test_generation_prompt()
        )

def test_review_response_schema_is_gemini_compatible():
    schema = _review_response_schema()

    assert isinstance(schema, types.Schema)
    assert schema.type == types.Type.OBJECT
    assert schema.required == ["summary", "findings"]

    findings = schema.properties["findings"]
    assert findings.type == types.Type.ARRAY

    finding = findings.items
    assert finding.type == types.Type.OBJECT

    assert finding.required == [
        "category",
        "severity",
        "title",
        "description",
        "file_path",
        "start_line",
    ]

    assert finding.properties["category"].enum == [
        "bug",
        "security",
        "performance",
        "code_quality",
    ]

    assert finding.properties["severity"].enum == [
        "critical",
        "high",
        "medium",
        "low",
    ]

    assert finding.properties["end_line"].nullable is True


def test_test_generation_response_schema_is_gemini_compatible():
    schema = _test_generation_response_schema()

    assert isinstance(schema, types.Schema)
    assert schema.type == types.Type.OBJECT
    assert schema.required == ["summary", "tests"]

    tests = schema.properties["tests"]
    assert tests.type == types.Type.ARRAY

    test_item = tests.items
    assert test_item.type == types.Type.OBJECT
    assert test_item.required == ["file_path", "test_code"]

    assert test_item.properties["file_path"].type == types.Type.STRING
    assert test_item.properties["test_code"].type == types.Type.STRING

@pytest.mark.anyio
async def test_generate_review_retries_after_503():
    mock_response = MagicMock()
    mock_response.text = '{"summary": "No issues found.", "findings": []}'

    provider = create_provider(
        side_effect=[
            errors.ServerError(503, {}),
            mock_response,
        ]
    )

    with patch(
        "app.services.gemini_provider.asyncio.sleep",
        new_callable=AsyncMock,
    ) as mock_sleep:
        result = await provider.generate_review(create_review_prompt())

    assert result.summary == "No issues found."
    assert provider.client.aio.models.generate_content.await_count == 2
    mock_sleep.assert_awaited_once()


@pytest.mark.anyio
async def test_generate_review_stops_after_max_retries():
    provider = create_provider(
        side_effect=[
            errors.ServerError(503, {}),
            errors.ServerError(503, {}),
            errors.ServerError(503, {}),
            errors.ServerError(503, {}),
        ]
    )

    with patch(
        "app.services.gemini_provider.asyncio.sleep",
        new_callable=AsyncMock,
    ) as mock_sleep:
        with pytest.raises(GeminiUnavailableError):
            await provider.generate_review(create_review_prompt())

    assert (
        provider.client.aio.models.generate_content.await_count
        == 4
    )
    assert mock_sleep.await_count == 2

@pytest.mark.anyio
async def test_generate_review_uses_fallback_model_after_primary_failure():
    mock_response = MagicMock()
    mock_response.text = (
        '{"summary": "Fallback review succeeded.", "findings": []}'
    )

    provider = create_provider(
        mock_response=mock_response,
        side_effect=[
            errors.ServerError(503, {}),
            errors.ServerError(503, {}),
            errors.ServerError(503, {}),
            mock_response,
        ],
    )

    with patch(
        "app.services.gemini_provider.asyncio.sleep",
        new_callable=AsyncMock,
    ):
        result = await provider.generate_review(
            create_review_prompt()
        )

    calls = (
        provider.client.aio.models.generate_content.await_args_list
    )

    assert result.summary == "Fallback review succeeded."
    assert len(calls) == 4
    assert calls[0].kwargs["model"] == "gemini-test-model"
    assert calls[3].kwargs["model"] == "gemini-fallback-test-model"

@pytest.mark.anyio
async def test_generate_tests_uses_fallback_model_after_primary_failure():
    mock_response = MagicMock()
    mock_response.text = """
    {
        "summary": "Fallback test generation succeeded.",
        "tests": [
            {
                "file_path": "tests/test_auth.py",
                "test_code": "def test_auth():\\n    assert True"
            }
        ]
    }
    """

    provider = create_provider(
        mock_response=mock_response,
        side_effect=[
            errors.ServerError(503, {}),
            errors.ServerError(503, {}),
            errors.ServerError(503, {}),
            mock_response,
        ],
    )

    with patch(
        "app.services.gemini_provider.asyncio.sleep",
        new_callable=AsyncMock,
    ):
        result = await provider.generate_tests(
            create_test_generation_prompt()
        )

    calls = (
        provider.client.aio.models.generate_content.await_args_list
    )

    assert result.summary == "Fallback test generation succeeded."
    assert len(calls) == 4
    assert calls[0].kwargs["model"] == "gemini-test-model"
    assert calls[3].kwargs["model"] == "gemini-fallback-test-model"

@pytest.mark.anyio
async def test_generate_review_does_not_use_fallback_when_disabled():
    provider = create_provider(
        side_effect=[
            errors.ServerError(503, {}),
            errors.ServerError(503, {}),
            errors.ServerError(503, {}),
        ],
    )
    provider.fallback_model = None

    with (
        patch(
            "app.services.gemini_provider.asyncio.sleep",
            new_callable=AsyncMock,
        ),
        pytest.raises(GeminiUnavailableError),
    ):
        await provider.generate_review(create_review_prompt())

    assert (
        provider.client.aio.models.generate_content.await_count
        == 3
    )

@pytest.mark.anyio
async def test_generate_tests_retries_after_network_error():
    mock_response = MagicMock()
    mock_response.text = """
    {
        "summary": "Generated tests.",
        "tests": [
            {
                "file_path": "tests/test_auth.py",
                "test_code": "def test_auth():\\n    assert True"
            }
        ]
    }
    """

    provider = create_provider(
        side_effect=[
            httpx2.ConnectError("Connection failed"),
            mock_response,
        ]
    )

    with patch(
        "app.services.gemini_provider.asyncio.sleep",
        new_callable=AsyncMock,
    ) as mock_sleep:
        result = await provider.generate_tests(
            create_test_generation_prompt()
        )

    assert result.summary == "Generated tests."
    assert provider.client.aio.models.generate_content.await_count == 2
    mock_sleep.assert_awaited_once()

@pytest.mark.anyio
async def test_generate_review_retries_after_timeout():
    mock_response = MagicMock()
    mock_response.text = '{"summary": "No issues found.", "findings": []}'

    provider = create_provider(
        side_effect=[
            httpx2.TimeoutException("Request timed out"),
            mock_response,
        ]
    )

    with patch(
        "app.services.gemini_provider.asyncio.sleep",
        new_callable=AsyncMock,
    ) as mock_sleep:
        result = await provider.generate_review(create_review_prompt())

    assert result.summary == "No issues found."
    assert provider.client.aio.models.generate_content.await_count == 2
    mock_sleep.assert_awaited_once()