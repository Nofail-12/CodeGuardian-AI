
from dataclasses import dataclass, field

from app.services.secret_redactor import SecretRedactor


@dataclass(frozen=True)
class DiffPreprocessingResult:
    """Result of preparing pull request files for AI review."""

    files: list[dict]
    skipped_files: list[dict] = field(default_factory=list)

    @property
    def total_files(self) -> int:
        return len(self.files)

    @property
    def skipped_count(self) -> int:
        return len(self.skipped_files)

    @property
    def total_secrets_detected(self) -> int:
        return sum(
            file["secrets_detected"]
            for file in self.files
        )


class AIDiffPreprocessor:
    """Validate, limit and redact pull request diffs."""

    MAX_FILES = 40
    MAX_PATCH_SIZE = 12_000
    MAX_TOTAL_PATCH_SIZE = 60_000

    ALLOWED_STATUSES = {
        "added",
        "removed",
        "modified",
        "renamed",
        "copied",
        "changed",
        "unchanged",
    }

    @classmethod
    def preprocess(
        cls,
        changed_files: list[dict],
    ) -> DiffPreprocessingResult:
        """Validate files and prepare safe patches for AI analysis."""

        if not isinstance(changed_files, list):
            raise ValueError("Changed files must be a list.")

        if len(changed_files) > cls.MAX_FILES:
            raise ValueError(
                f"Pull request exceeds the maximum of "
                f"{cls.MAX_FILES} changed files."
            )

        processed_files = []
        skipped_files = []
        total_patch_size = 0

        for file in changed_files:
            if not isinstance(file, dict):
                raise ValueError(
                    "Pull request contains invalid file data."
                )

            filename = file.get("filename")
            status = file.get("status")
            additions = file.get("additions")
            deletions = file.get("deletions")
            changes = file.get("changes")
            patch = file.get("patch")

            if (
                not isinstance(filename, str)
                or not filename.strip()
                or not isinstance(status, str)
                or status not in cls.ALLOWED_STATUSES
                or not isinstance(additions, int)
                or isinstance(additions, bool)
                or not isinstance(deletions, int)
                or isinstance(deletions, bool)
                or not isinstance(changes, int)
                or isinstance(changes, bool)
                or additions < 0
                or deletions < 0
                or changes < 0
            ):
                raise ValueError(
                    "Pull request contains invalid file metadata."
                )

            if not isinstance(patch, str) or not patch.strip():
                skipped_files.append(
                    {
                        "filename": filename,
                        "reason": "No text patch available.",
                    }
                )
                continue

            patch_size = len(patch)

            if patch_size > cls.MAX_PATCH_SIZE:
                skipped_files.append(
                    {
                        "filename": filename,
                        "reason": "File patch exceeds the per-file size limit.",
                    }
                )
                continue

            if (
                total_patch_size + patch_size
                > cls.MAX_TOTAL_PATCH_SIZE
            ):
                skipped_files.append(
                    {
                        "filename": filename,
                        "reason": "Including this patch would exceed the total size limit.",
                    }
                )
                continue

            try:
                redaction_result = SecretRedactor.redact(patch)
            except Exception as exc:
                raise ValueError(
                    "Could not safely redact a pull request patch."
                ) from exc

            processed_files.append(
                {
                    "filename": filename,
                    "status": status,
                    "additions": additions,
                    "deletions": deletions,
                    "changes": changes,
                    "original_patch": patch,
                    "patch": redaction_result.redacted_text,
                    "secrets_detected": (
                        redaction_result.secrets_detected
                    ),
                }
            )

            total_patch_size += patch_size

        return DiffPreprocessingResult(
            files=processed_files,
            skipped_files=skipped_files,
        )
