
import pytest

from app.core.github_token_encryption import (
    decrypt_github_token,
    encrypt_github_token,
)


def test_encrypt_and_decrypt_token():
    token = "github_test_access_token"

    encrypted = encrypt_github_token(token)

    assert encrypted != token
    assert decrypt_github_token(encrypted) == token


def test_encryption_produces_different_ciphertext():
    token = "github_test_access_token"

    encrypted_one = encrypt_github_token(token)
    encrypted_two = encrypt_github_token(token)

    assert encrypted_one != encrypted_two


def test_encrypt_empty_token():
    with pytest.raises(ValueError):
        encrypt_github_token("")


def test_decrypt_empty_token():
    with pytest.raises(ValueError):
        decrypt_github_token("")


def test_decrypt_invalid_token():
    with pytest.raises(ValueError):
        decrypt_github_token("invalid_encrypted_token")
