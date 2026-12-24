
import pytest

from app.services.secret_redactor import SecretRedactor


def test_redacts_github_token():
    result = SecretRedactor.redact(
        "token = ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ123456"
    )

    assert "[REDACTED]" in result.redacted_text
    assert "ghp_" not in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_google_api_key():
    result = SecretRedactor.redact(
        "key = AIza123456789012345678901234567890123"
    )

    assert "[REDACTED]" in result.redacted_text
    assert "AIza" not in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_aws_access_key():
    result = SecretRedactor.redact(
        "aws_key = AKIAIOSFODNN7EXAMPLE"
    )

    assert "AKIA" not in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_bearer_token():
    result = SecretRedactor.redact(
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.test.signature"
    )

    assert "Bearer eyJ" not in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_password_assignment():
    result = SecretRedactor.redact(
        'password="super-secret-password"'
    )

    assert "super-secret-password" not in result.redacted_text
    assert "password=" in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_api_key_assignment():
    result = SecretRedactor.redact(
        "api_key = my_private_api_key_123"
    )

    assert "my_private_api_key_123" not in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_private_key():
    private_key = (
        "-----BEGIN PRIVATE KEY-----\n"
        "example-private-key-content\n"
        "-----END PRIVATE KEY-----"
    )

    result = SecretRedactor.redact(private_key)

    assert "example-private-key-content" not in result.redacted_text
    assert result.redacted_text == "[REDACTED]"
    assert result.secrets_detected == 1


def test_preserves_text_without_secrets():
    text = "def calculate_total(price, tax):\n    return price + tax"

    result = SecretRedactor.redact(text)

    assert result.redacted_text == text
    assert result.secrets_detected == 0


def test_preserves_original_input():
    original = "password=private-value"

    SecretRedactor.redact(original)

    assert original == "password=private-value"


def test_rejects_non_string_input():
    with pytest.raises(
        ValueError,
        match="Text to redact must be a string",
    ):
        SecretRedactor.redact(None)


def test_redacts_multiple_secrets_in_same_text():
    text = (
        "password=secret123\n"
        "api_key=my_api_secret_456\n"
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.signature"
    )

    result = SecretRedactor.redact(text)

    assert "secret123" not in result.redacted_text
    assert "my_api_secret_456" not in result.redacted_text
    assert "eyJhbGci" not in result.redacted_text
    assert result.secrets_detected == 3


def test_assignment_redaction_is_case_insensitive():
    result = SecretRedactor.redact(
        "PASSWORD=hidden-value"
    )

    assert "hidden-value" not in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_secret_without_removing_assignment_name():
    result = SecretRedactor.redact(
        "access_token = confidential-token"
    )

    assert result.redacted_text == (
        "access_token = [REDACTED]"
    )
    assert result.secrets_detected == 1


def test_does_not_change_unrelated_code():
    text = (
        "password = get_user_password()\n"
        "def authenticate(user):\n"
        "    return user.is_authenticated"
    )

    result = SecretRedactor.redact(text)

    assert result.redacted_text == text
    assert result.secrets_detected == 0


def test_redacts_github_fine_grained_token():
    result = SecretRedactor.redact(
        "token = github_pat_ABCDEFGHIJKLMNOPQRSTUVWXYZ123456"
    )

    assert "github_pat_" not in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_aws_temporary_access_key():
    result = SecretRedactor.redact(
        "aws_key = ASIA1234567890ABCDEF"
    )

    assert "ASIA" not in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_password_containing_spaces():
    result = SecretRedactor.redact(
        'password = "my very secret password"'
    )

    assert "my very secret password" not in result.redacted_text
    assert result.redacted_text == (
        'password = "[REDACTED]"'
    )
    assert result.secrets_detected == 1


def test_redacts_single_quoted_api_key():
    result = SecretRedactor.redact(
        "api_key = 'private-key-123'"
    )

    assert "private-key-123" not in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_database_connection_password():
    result = SecretRedactor.redact(
        "DATABASE_URL=postgresql://admin:secret123@localhost:5432/app"
    )

    assert "secret123" not in result.redacted_text
    assert "[REDACTED]" in result.redacted_text
    assert result.secrets_detected == 1


def test_redacts_ssh_private_key():
    private_key = (
        "-----BEGIN OPENSSH PRIVATE KEY-----\n"
        "private-key-content\n"
        "-----END OPENSSH PRIVATE KEY-----"
    )

    result = SecretRedactor.redact(private_key)

    assert "private-key-content" not in result.redacted_text
    assert result.secrets_detected == 1
