import httpx2
from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from app.schemas.ai_test_generation import AITestGenerationResponse
from app.services.ai_test_generation_prompt import TestGenerationPrompt

from app.core.config import get_settings
from app.schemas.ai_review import AIReviewResponse

from app.services.ai_review_prompt import ReviewPrompt


class GeminiProviderError(Exception):
    """Base exception for Gemini provider failures."""


class GeminiAuthenticationError(GeminiProviderError):
    """Gemini authentication or permission failure."""


class GeminiRateLimitError(GeminiProviderError):
    """Gemini API rate limit or quota exceeded."""


class GeminiUnavailableError(GeminiProviderError):
    """Gemini service or network is temporarily unavailable."""


class GeminiRequestError(GeminiProviderError):
    """Gemini rejected the request."""


class GeminiResponseError(GeminiProviderError):
    """Gemini returned an empty or invalid response."""

def _review_response_schema() -> types.Schema:
    """Build a Gemini-compatible schema for AI code reviews."""

    finding_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "category": types.Schema(
                type=types.Type.STRING,
                enum=[
                    "bug",
                    "security",
                    "performance",
                    "code_quality",
                ],
            ),
            "severity": types.Schema(
                type=types.Type.STRING,
                enum=[
                    "critical",
                    "high",
                    "medium",
                    "low",
                ],
            ),
            "title": types.Schema(type=types.Type.STRING),
            "description": types.Schema(type=types.Type.STRING),
            "file_path": types.Schema(type=types.Type.STRING),
            "start_line": types.Schema(type=types.Type.INTEGER),
            "end_line": types.Schema(
                type=types.Type.INTEGER,
                nullable=True,
            ),
        },
        required=[
            "category",
            "severity",
            "title",
            "description",
            "file_path",
            "start_line",
        ],
    )

    return types.Schema(
        type=types.Type.OBJECT,
        properties={
            "summary": types.Schema(type=types.Type.STRING),
            "findings": types.Schema(
                type=types.Type.ARRAY,
                items=finding_schema,
            ),
        },
        required=["summary", "findings"],
    )


def _test_generation_response_schema() -> types.Schema:
    """Build a Gemini-compatible schema for generated pytest files."""

    test_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "file_path": types.Schema(type=types.Type.STRING),
            "test_code": types.Schema(type=types.Type.STRING),
        },
        required=["file_path", "test_code"],
    )

    return types.Schema(
        type=types.Type.OBJECT,
        properties={
            "summary": types.Schema(type=types.Type.STRING),
            "tests": types.Schema(
                type=types.Type.ARRAY,
                items=test_schema,
            ),
        },
        required=["summary", "tests"],
    )

class GeminiProvider:
    """Handles communication with the Google Gemini API."""

    def __init__(self):
        settings = get_settings()

        if not settings.GEMINI_API_KEY:
            raise RuntimeError(
                "GEMINI_API_KEY is not configured."
            )

        self.client = genai.Client(
            api_key=settings.GEMINI_API_KEY
        )

        self.model_name = settings.GEMINI_MODEL

    async def generate_review(
        self,
        prompt: ReviewPrompt,
    ) -> AIReviewResponse:
        """Generate a structured code review using Gemini."""

        try:
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=prompt.user_content,
                config=types.GenerateContentConfig(
                    system_instruction=prompt.system_instruction,
                    response_mime_type="application/json",
                    response_schema=_review_response_schema(),
                    temperature=0.1,
                ),
            )

        except errors.ClientError as exc:
            if exc.code in (401, 403):
                raise GeminiAuthenticationError(
                    "Gemini authentication or permission failed."
                ) from exc

            if exc.code == 429:
                raise GeminiRateLimitError(
                    "Gemini API rate limit or quota exceeded."
                ) from exc

            raise GeminiRequestError(
                "Gemini rejected the request."
            ) from exc

        except errors.ServerError as exc:
            raise GeminiUnavailableError(
                "Gemini service is temporarily unavailable."
            ) from exc

        except httpx2.HTTPError as exc:
            raise GeminiUnavailableError(
                "Could not connect to the Gemini service."
            ) from exc

        except errors.APIError as exc:
            raise GeminiProviderError(
                "An unexpected Gemini API error occurred."
            ) from exc

        if not response.text:
            raise GeminiResponseError(
                "Gemini returned an empty response."
            )

        try:
            return AIReviewResponse.model_validate_json(
                response.text
            )

        except ValidationError as exc:
            raise GeminiResponseError(
                "Gemini returned a response that failed validation."
            ) from exc

    async def generate_tests(
        self,
        prompt: TestGenerationPrompt,
    ) -> AITestGenerationResponse:
        """Generate structured pytest files using Gemini."""

        try:
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=prompt.user_content,
                config=types.GenerateContentConfig(
                    system_instruction=prompt.system_instruction,
                    response_mime_type="application/json",
                    response_schema=_test_generation_response_schema(),
                    temperature=0.2,
                ),
            )

        except errors.ClientError as exc:
            if exc.code in (401, 403):
                raise GeminiAuthenticationError(
                    "Gemini authentication or permission failed."
                ) from exc

            if exc.code == 429:
                raise GeminiRateLimitError(
                    "Gemini API rate limit or quota exceeded."
                ) from exc

            raise GeminiRequestError(
                "Gemini rejected the request."
            ) from exc

        except errors.ServerError as exc:
            raise GeminiUnavailableError(
                "Gemini service is temporarily unavailable."
            ) from exc

        except httpx2.HTTPError as exc:
            raise GeminiUnavailableError(
                "Could not connect to the Gemini service."
            ) from exc

        except errors.APIError as exc:
            raise GeminiProviderError(
                "An unexpected Gemini API error occurred."
            ) from exc

        if not response.text:
            raise GeminiResponseError(
                "Gemini returned an empty response."
            )

        try:
            return AITestGenerationResponse.model_validate_json(
                response.text
            )

        except ValidationError as exc:
            raise GeminiResponseError(
                "Gemini returned a response that failed validation."
            ) from exc
