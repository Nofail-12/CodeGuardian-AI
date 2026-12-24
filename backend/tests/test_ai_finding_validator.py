
import pytest

from app.schemas.ai_review import (
    AIReviewResponse,
    ReviewFindingInput,
)
from app.services.ai_finding_validator import AIFindingValidator


def create_finding(**overrides):
    data = {
        "category": "bug",
        "severity": "high",
        "title": "Potential bug",
        "description": "This change may produce an incorrect result.",
        "file_path": "app/main.py",
        "start_line": 2,
        "end_line": None,
    }

    data.update(overrides)

    return ReviewFindingInput(**data)


def create_review(findings=None):
    return AIReviewResponse(
        summary="Review completed.",
        findings=findings or [],
    )


def create_file(
    filename="app/main.py",
    original_patch=(
        "@@ -1,1 +1,3 @@\n"
        " context_line()\n"
        "+added_line()\n"
        "+another_added_line()"
    ),
):
    return {
        "filename": filename,
        "original_patch": original_patch,
    }


def test_get_added_lines():
    patch = (
        "@@ -1,1 +1,3 @@\n"
        " context_line()\n"
        "+added_line()\n"
        "+another_added_line()"
    )

    assert AIFindingValidator._get_added_lines(patch) == {2, 3}


def test_get_added_lines_with_deleted_lines():
    patch = (
        "@@ -1,3 +1,3 @@\n"
        " context_line()\n"
        "-old_line()\n"
        "+new_line()\n"
        " another_context_line()"
    )

    assert AIFindingValidator._get_added_lines(patch) == {2}


def test_get_added_lines_with_multiple_hunks():
    patch = (
        "@@ -1,1 +1,2 @@\n"
        "+first_added_line()\n"
        " existing_line()\n"
        "@@ -10,0 +11,1 @@\n"
        "+second_added_line()"
    )

    assert AIFindingValidator._get_added_lines(patch) == {1, 11}


def test_get_added_lines_ignores_no_newline_marker():
    patch = (
        "@@ -1,0 +1,1 @@\n"
        "+added_line()\n"
        "\\ No newline at end of file"
    )

    assert AIFindingValidator._get_added_lines(patch) == {1}


@pytest.mark.parametrize(
    "patch",
    [
        "added_line()",
        "@@ invalid @@\n+added_line()",
        "@@ -1,1 +1,2 @@\n+added_line()",
        "@@ -1,1 +1,1 @@\n+added_line()",
        "@@ -1,1 +1,1 @@\n context_line()\n+extra_line()",
        "@@ -1,1 +1,1 @@\n-invalid_line()\n context_line()",
    ],
)
def test_get_added_lines_rejects_malformed_patches(patch):
    with pytest.raises(ValueError):
        AIFindingValidator._get_added_lines(patch)


def test_validate_accepts_finding_on_added_line():
    review = create_review([
        create_finding(start_line=2),
    ])

    result = AIFindingValidator.validate(
        review,
        [create_file()],
    )

    assert result is review


def test_validate_accepts_finding_spanning_added_lines():
    review = create_review([
        create_finding(
            start_line=2,
            end_line=3,
        ),
    ])

    result = AIFindingValidator.validate(
        review,
        [create_file()],
    )

    assert result is review


def test_validate_rejects_unknown_file():
    review = create_review([
        create_finding(file_path="app/other.py"),
    ])

    with pytest.raises(ValueError, match="outside the pull request diff"):
        AIFindingValidator.validate(review, [create_file()])


def test_validate_rejects_unchanged_line():
    review = create_review([
        create_finding(start_line=1),
    ])

    with pytest.raises(ValueError, match="line that was not added"):
        AIFindingValidator.validate(review, [create_file()])


def test_validate_rejects_deleted_or_non_added_line():
    review = create_review([
        create_finding(start_line=4),
    ])

    with pytest.raises(ValueError, match="line that was not added"):
        AIFindingValidator.validate(review, [create_file()])


def test_validate_rejects_end_line_not_added():
    review = create_review([
        create_finding(
            start_line=2,
            end_line=4,
        ),
    ])

    with pytest.raises(ValueError, match="end line was not added"):
        AIFindingValidator.validate(review, [create_file()])


def test_validate_rejects_range_spanning_unchanged_line():
    review = create_review([
        create_finding(
            start_line=1,
            end_line=3,
        ),
    ])

    file = create_file(
        original_patch=(
            "@@ -1,1 +1,3 @@\n"
            "+first_added_line()\n"
            " context_line()\n"
            "+second_added_line()"
        )
    )

    with pytest.raises(ValueError, match="spans lines that were not added"):
        AIFindingValidator.validate(review, [file])


def test_validate_rejects_duplicate_file_paths():
    review = create_review()

    with pytest.raises(ValueError, match="Duplicate file paths"):
        AIFindingValidator.validate(
            review,
            [create_file(), create_file()],
        )


def test_validate_rejects_invalid_processed_file():
    review = create_review()

    with pytest.raises(ValueError, match="incomplete"):
        AIFindingValidator.validate(
            review,
            [{"filename": "app/main.py"}],
        )


def test_validate_rejects_non_review_input():
    with pytest.raises(ValueError, match="validated AIReviewResponse"):
        AIFindingValidator.validate(
            {"summary": "invalid"},
            [create_file()],
        )
