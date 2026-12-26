
from app.schemas.ai_review import AIReviewResponse
from app.schemas.github_review import GitHubReviewComment
from app.services.ai_finding_validator import AIFindingValidator


class GitHubReviewCommentMapper:
    """Convert validated AI findings into GitHub inline comments."""

    @classmethod
    def map_review(
        cls,
        review: AIReviewResponse,
        processed_files: list[dict],
    ) -> list[GitHubReviewComment]:
        """Map validated review findings to GitHub diff locations."""

        AIFindingValidator.validate(
            review=review,
            processed_files=processed_files,
        )

        comments = []

        for finding in review.findings:
            line = (
                finding.end_line
                if finding.end_line is not None
                else finding.start_line
            )

            body = (
                f"**[{finding.severity.upper()}] "
                f"{finding.title}**\n\n"
                f"{finding.description}"
            )

            comment_data = {
                "path": finding.file_path,
                "body": body,
                "line": line,
                "side": "RIGHT",
            }

            if finding.end_line is not None:
                comment_data["start_line"] = finding.start_line
                comment_data["start_side"] = "RIGHT"

            comments.append(
                GitHubReviewComment(**comment_data)
            )

        return comments
