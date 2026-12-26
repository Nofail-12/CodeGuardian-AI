
import pytest

from app.schemas.ai_review import (
    AIReviewResponse,
    ReviewFindingInput,
)
from app.services.github_review_comment_mapper import (
    GitHubReviewCommentMapper,
)


def create_finding(**overrides):
    data = {
        "category": "bug",
        "severity": "high",
        "title": "Potential authentication bug",
        "description": "This condition may allow unauthorized access.",
        "file_path": "app/auth.py",
        "start_line": 2,
        "end_line": None,
    }

    data.update(overrides)

    return ReviewFindingInput(**data)


def create_review(findings):
    return AIReviewResponse(
        summary="Review completed.",
        findings=findings,
    )


def create_file():
    return {
        "filename": "app/auth.py",
        "original_patch": (
            "@@ -1,1 +1,3 @@\n"
            " context_line()\n"
            "+added_line()\n"
            "+another_added_line()"
        ),
        "patch": (
            "@@ -1,1 +1,3 @@\n"
            " context_line()\n"
            "+added_line()\n"
            "+another_added_line()"
        ),
    }


def test_maps_single_line_finding():
    review = create_review([
        create_finding(start_line=2),
    ])

    comments = GitHubReviewCommentMapper.map_review(
        review,
        [create_file()],
    )

    assert len(comments) == 1
    assert comments[0].path == "app/auth.py"
    assert comments[0].line == 2
    assert comments[0].side == "RIGHT"
    assert comments[0].start_line is None
    assert "[HIGH]" in comments[0].body


def test_maps_multiline_finding():
    review = create_review([
        create_finding(
            start_line=2,
            end_line=3,
        ),
    ])

    comments = GitHubReviewCommentMapper.map_review(
        review,
        [create_file()],
    )

    assert len(comments) == 1
    assert comments[0].start_line == 2
    assert comments[0].start_side == "RIGHT"
    assert comments[0].line == 3
    assert comments[0].side == "RIGHT"


def test_maps_multiple_findings():
    review = create_review([
        create_finding(start_line=2),
        create_finding(
            title="Another issue",
            start_line=3,
        ),
    ])

    comments = GitHubReviewCommentMapper.map_review(
        review,
        [create_file()],
    )

    assert len(comments) == 2
    assert comments[0].line == 2
    assert comments[1].line == 3


def test_rejects_finding_on_unchanged_line():
    review = create_review([
        create_finding(start_line=1),
    ])

    with pytest.raises(
        ValueError,
        match="line that was not added",
    ):
        GitHubReviewCommentMapper.map_review(
            review,
            [create_file()],
        )


def test_rejects_finding_outside_pull_request_diff():
    review = create_review([
        create_finding(file_path="app/other.py"),
    ])

    with pytest.raises(
        ValueError,
        match="outside the pull request diff",
    ):
        GitHubReviewCommentMapper.map_review(
            review,
            [create_file()],
        )


def test_maps_empty_review_to_empty_comments():
    review = create_review([])

    comments = GitHubReviewCommentMapper.map_review(
        review,
        [create_file()],
    )

    assert comments == []


def test_rejects_multiline_finding_spanning_unchanged_line():
    review = create_review([
        create_finding(
            start_line=2,
            end_line=4,
        ),
    ])

    file_data = {
        "filename": "app/auth.py",
        "original_patch": (
            "@@ -1,2 +1,4 @@\n"
            " context_line()\n"
            "+added_line()\n"
            " unchanged_line()\n"
            "+another_added_line()"
        ),
        "patch": "",
    }

    with pytest.raises(
        ValueError,
        match="lines that were not added",
    ):
        GitHubReviewCommentMapper.map_review(
            review,
            [file_data],
        )
