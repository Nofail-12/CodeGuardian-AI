
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def get_fernet() -> Fernet:
    """
    Create a Fernet encryption instance using application settings.
    """

    settings = get_settings()

    if not settings.GITHUB_TOKEN_ENCRYPTION_KEY:
        raise RuntimeError(
            "GITHUB_TOKEN_ENCRYPTION_KEY is not configured."
        )

    try:
        return Fernet(
            settings.GITHUB_TOKEN_ENCRYPTION_KEY.encode()
        )
    except (ValueError, TypeError) as exc:
        raise RuntimeError(
            "GITHUB_TOKEN_ENCRYPTION_KEY is invalid."
        ) from exc


def encrypt_github_token(token: str) -> str:
    """Encrypt a GitHub access token."""

    if not token:
        raise ValueError("GitHub token cannot be empty.")

    encrypted = get_fernet().encrypt(token.encode())

    return encrypted.decode()


def decrypt_github_token(encrypted_token: str) -> str:
    """Decrypt a stored GitHub access token."""

    if not encrypted_token:
        raise ValueError("Encrypted token cannot be empty.")

    try:
        decrypted = get_fernet().decrypt(
            encrypted_token.encode()
        )
        return decrypted.decode()
    except (InvalidToken, ValueError, TypeError) as exc:
        raise ValueError(
            "Unable to decrypt GitHub access token."
        ) from exc
