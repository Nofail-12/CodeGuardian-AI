
import re

from dataclasses import dataclass


@dataclass(frozen=True)
class SecretRedactionResult:
    """Contains redacted text and the number of detected secrets."""

    redacted_text: str
    secrets_detected: int


class SecretRedactor:
    """Detect and redact common credentials from source code."""

    REDACTED_VALUE = "[REDACTED]"

    PATTERNS = [
        # GitHub personal access tokens and fine-grained tokens.
        re.compile(
            r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"
        ),

        # Google API keys.
        re.compile(
            r"\bAIza[0-9A-Za-z_-]{30,}\b"
        ),

        # AWS access key IDs.
        re.compile(
            r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"
        ),

        # Private keys, including common PEM variants.
        re.compile(
            r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"
            r".*?"
            r"-----END (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----",
            re.DOTALL,
        ),

        # Bearer authorization credentials.
        re.compile(
            r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+"
        ),

        # Passwords, API keys, secrets and tokens in assignments.
        re.compile(
            r"""(?i)\b(password|passwd|api[_-]?key|secret|access[_-]?token)"""
            r"""(\s*[:=]\s*)"""
            r"""(?![A-Za-z_][A-Za-z0-9_]*\s*\()"""
            r"""(?:"([^"]*)"|'([^']*)'|([^\s,;#]+))"""
        ),

        # Passwords embedded in database connection URLs.
        re.compile(
            r"""(?i)(://[^:/@\s]+:)"""
            r"""([^@/\s]+)"""
            r"""(@)"""
        ),
    ]

    @classmethod
    def redact(cls, text: str) -> SecretRedactionResult:
        """Redact recognized secrets without modifying the input."""

        if not isinstance(text, str):
            raise ValueError("Text to redact must be a string.")

        redacted_text = text
        secrets_detected = 0

        for index, pattern in enumerate(cls.PATTERNS):

            if index == 5:

                def replace_assignment(match):
                    nonlocal secrets_detected

                    secrets_detected += 1

                    value = (
                        match.group(3)
                        or match.group(4)
                        or match.group(5)
                        or ""
                    )

                    quote = (
                        '"' if match.group(3) is not None
                        else "'" if match.group(4) is not None
                        else ""
                    )

                    return (
                        f"{match.group(1)}"
                        f"{match.group(2)}"
                        f"{quote}{cls.REDACTED_VALUE}{quote}"
                    )

                redacted_text = pattern.sub(
                    replace_assignment,
                    redacted_text,
                )

            elif index == 6:

                def replace_connection_password(match):
                    nonlocal secrets_detected

                    secrets_detected += 1

                    return (
                        f"{match.group(1)}"
                        f"{cls.REDACTED_VALUE}"
                        f"{match.group(3)}"
                    )

                redacted_text = pattern.sub(
                    replace_connection_password,
                    redacted_text,
                )

            else:

                def replace_secret(match):
                    nonlocal secrets_detected

                    secrets_detected += 1
                    return cls.REDACTED_VALUE

                redacted_text = pattern.sub(
                    replace_secret,
                    redacted_text,
                )

        return SecretRedactionResult(
            redacted_text=redacted_text,
            secrets_detected=secrets_detected,
        )
