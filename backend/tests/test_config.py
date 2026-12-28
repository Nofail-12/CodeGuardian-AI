from app.core.config import Settings


def test_application_settings():
    settings = Settings(
        _env_file=None,
    )

    assert settings.APP_NAME == "CodeGuardian AI"
    assert settings.APP_VERSION == "0.1.0"
    assert settings.ENVIRONMENT == "development"
    assert settings.API_V1_PREFIX == "/api/v1"


def test_empty_credentials_are_none():
    settings = Settings(
        _env_file=None,
    )

    assert settings.GEMINI_API_KEY is None
    assert settings.GITHUB_CLIENT_ID is None
    assert settings.GITHUB_CLIENT_SECRET is None

def test_gemini_fallback_model_has_default():
    settings = Settings(_env_file=None)

    assert settings.GEMINI_MODEL == "gemini-3.8-flash"
    assert settings.GEMINI_FALLBACK_MODEL == "gemini-3.7-flash"


def test_gemini_fallback_model_can_be_disabled():
    settings = Settings(
        _env_file=None,
        GEMINI_FALLBACK_MODEL=None,
    )

    assert settings.GEMINI_FALLBACK_MODEL is None
