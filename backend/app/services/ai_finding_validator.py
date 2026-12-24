
import re

from app.schemas.ai_review import AIReviewResponse


class AIFindingValidator:
    """Validate AI findings against the original GitHub pull request diff."""

    HUNK_PATTERN = re.compile(
        r"^@@ -\d+(?:,(\d+))? "
        r"\+(\d+)(?:,(\d+))? @@"
    )

    @classmethod
    def _get_added_lines(cls, patch: str) -> set[int]:
        """Extract new-file line numbers containing added lines."""

        if not isinstance(patch, str) or not patch.strip():
            raise ValueError("Diff patch must be a non-empty string.")

        added_lines = set()
        new_line_number = None
        old_remaining = 0
        new_remaining = 0

        for line in patch.splitlines():

            if line.startswith("@@"):

                if (
                    new_line_number is not None
                    and (old_remaining != 0 or new_remaining != 0)
                ):
                    raise ValueError(
                        "Diff hunk line counts are incomplete."
                    )

                match = cls.HUNK_PATTERN.match(line)

                if match is None:
                    raise ValueError("Invalid diff hunk header.")

                old_remaining = (
                    int(match.group(1))
                    if match.group(1) is not None
                    else 1
                )

                new_line_number = int(match.group(2))

                new_remaining = (
                    int(match.group(3))
                    if match.group(3) is not None
                    else 1
                )

                continue

            if line.startswith("\\"):
                continue

            if new_line_number is None:
                raise ValueError(
                    "Diff content has no valid hunk header."
                )

            if line.startswith("+"):

                if new_remaining <= 0:
                    raise ValueError(
                        "Diff exceeds its declared new-line range."
                    )

                added_lines.add(new_line_number)
                new_line_number += 1
                new_remaining -= 1

            elif line.startswith("-"):

                if old_remaining <= 0:
                    raise ValueError(
                        "Diff exceeds its declared old-line range."
                    )

                old_remaining -= 1

            elif line.startswith(" "):

                if old_remaining <= 0 or new_remaining <= 0:
                    raise ValueError(
                        "Diff exceeds its declared hunk range."
                    )

                old_remaining -= 1
                new_line_number += 1
                new_remaining -= 1

            else:
                raise ValueError(
                    "Diff contains an invalid line prefix."
                )

        if new_line_number is None:
            raise ValueError("Diff contains no valid hunks.")

        if old_remaining != 0 or new_remaining != 0:
            raise ValueError(
                "Diff hunk line counts are incomplete."
            )

        return added_lines

    @classmethod
    def validate(
        cls,
        review: AIReviewResponse,
        processed_files: list[dict],
    ) -> AIReviewResponse:
        """Reject findings that do not reference actual added diff lines."""

        if not isinstance(review, AIReviewResponse):
            raise ValueError(
                "Review must be a validated AIReviewResponse."
            )

        if not isinstance(processed_files, list):
            raise ValueError("Processed files must be a list.")

        added_lines_by_file = {}

        for file in processed_files:

            if not isinstance(file, dict):
                raise ValueError("Processed file data is invalid.")

            filename = file.get("filename")
            original_patch = file.get("original_patch")

            if (
                not isinstance(filename, str)
                or not filename.strip()
                or not isinstance(original_patch, str)
            ):
                raise ValueError("Processed file data is incomplete.")

            if filename in added_lines_by_file:
                raise ValueError("Duplicate file paths in processed diff.")

            added_lines_by_file[filename] = cls._get_added_lines(
                original_patch
            )

        for finding in review.findings:

            added_lines = added_lines_by_file.get(
                finding.file_path
            )

            if added_lines is None:
                raise ValueError(
                    "AI finding references a file outside the pull request diff."
                )

            if finding.start_line not in added_lines:
                raise ValueError(
                    "AI finding references a line that was not added."
                )

            if (
                finding.end_line is not None
                and finding.end_line not in added_lines
            ):
                raise ValueError(
                    "AI finding end line was not added."
                )

            if (
                finding.end_line is not None
                and any(
                    line not in added_lines
                    for line in range(
                        finding.start_line,
                        finding.end_line + 1,
                    )
                )
            ):
                raise ValueError(
                    "AI finding spans lines that were not added."
                )

        return review
