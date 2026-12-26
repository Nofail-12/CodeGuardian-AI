
import pytest
from pydantic import ValidationError

from app.schemas.github_review import GitHubReviewComment

from app.schemas.github_review import GitHubReviewRequest


def test_github_review_comment_accepts_single_line():
    comment = GitHubReviewComment(
        path="app/auth.py",
        body="This condition may allow unauthorized access.",
        line=15,
    )

    assert comment.path == "app/auth.py"
    assert comment.line == 15
    assert comment.side == "RIGHT"
    assert comment.start_line is None


def test_github_review_comment_accepts_multiline():
    comment = GitHubReviewComment(
        path="app/auth.py",
        body="This entire block needs additional validation.",
        start_line=10,
        start_side="RIGHT",
        line=15,
    )

    assert comment.start_line == 10
    assert comment.line == 15


def test_github_review_comment_rejects_invalid_line():
    with pytest.raises(ValidationError):
        GitHubReviewComment(
            path="app/auth.py",
            body="Invalid line.",
            line=0,
        )


def test_github_review_comment_rejects_missing_start_side():
    with pytest.raises(ValidationError):
        GitHubReviewComment(
            path="app/auth.py",
            body="Invalid multiline comment.",
            start_line=10,
            line=15,
        )


def test_github_review_comment_rejects_invalid_range():
    with pytest.raises(
        ValidationError,
        match="start_line must be smaller than line",
    ):
        GitHubReviewComment(
            path="app/auth.py",
            body="Invalid range.",
            start_line=15,
            start_side="RIGHT",
            line=10,
        )


def test_github_review_comment_rejects_extra_fields():
    with pytest.raises(ValidationError):
        GitHubReviewComment(
            path="app/auth.py",
            body="Test comment.",
            line=10,
            unexpected_field="not allowed",
        )


def test_github_review_comment_rejects_empty_path():
    with pytest.raises(ValidationError):
        GitHubReviewComment(
            path="   ",
            body="Test comment.",
            line=10,
        )


def test_github_review_comment_rejects_empty_body():
    with pytest.raises(ValidationError):
        GitHubReviewComment(
            path="app/auth.py",
            body="   ",
            line=10,
        )


def test_github_review_comment_rejects_boolean_line():
    with pytest.raises(ValidationError):
        GitHubReviewComment(
            path="app/auth.py",
            body="Test comment.",
            line=True,
        )


def test_github_review_comment_rejects_unknown_side():
    with pytest.raises(ValidationError):
        GitHubReviewComment(
            path="app/auth.py",
            body="Test comment.",
            line=10,
            side="LEFT",
        )


def test_github_review_comment_rejects_multiline_start_after_end():
    with pytest.raises(ValidationError):
        GitHubReviewComment(
            path="app/auth.py",
            body="Invalid multiline range.",
            start_line=20,
            start_side="RIGHT",
            line=20,
        )


def test_github_review_request_defaults_to_comment():
    request = GitHubReviewRequest(
        commit_id="a" * 40,
        body="CodeGuardian review completed.",
        comments=[
            GitHubReviewComment(
                path="app/auth.py",
                body="Validate this condition.",
                line=10,
            )
        ],
    )

    assert request.event == "COMMENT"
    assert request.commit_id == "a" * 40
    assert len(request.comments) == 1


@pytest.mark.parametrize(
    "commit_id",
    [
        "invalid",
        "a" * 39,
        "a" * 41,
        "g" * 40,
    ],
)
def test_github_review_request_rejects_invalid_commit_sha(
    commit_id,
):
    with pytest.raises(ValidationError):
        GitHubReviewRequest(
            commit_id=commit_id,
            body="Review completed.",
            comments=[],
        )


def test_github_review_request_accepts_explicit_event():
    request = GitHubReviewRequest(
        commit_id="a" * 40,
        body="Changes requested.",
        event="REQUEST_CHANGES",
        comments=[
            GitHubReviewComment(
                path="app/auth.py",
                body="Fix this validation.",
                line=10,
            )
        ],
    )

    assert request.event == "REQUEST_CHANGES"


def test_github_review_request_rejects_invalid_event():
    with pytest.raises(ValidationError):
        GitHubReviewRequest(
            commit_id="a" * 40,
            body="Review completed.",
            event="MERGE",
            comments=[],
        )


def test_github_review_request_accepts_empty_comments():
    request = GitHubReviewRequest(
        commit_id="a" * 40,
        body="No actionable findings were identified.",
    )

    assert request.comments == []
