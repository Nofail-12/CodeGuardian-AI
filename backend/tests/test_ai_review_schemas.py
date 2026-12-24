
import pytest
from pydantic import ValidationError

from app.schemas.ai_review import AIReviewResponse, ReviewFindingInput


def valid_finding():
    return {
        "category": "bug",
        "severity": "high",
        "title": "Potential null reference",
        "description": "This variable may be None before being accessed.",
        "file_path": "app/services/user_service.py",
        "start_line": 15,
        "end_line": 17,
    }


def test_valid_review_finding():
    finding = ReviewFindingInput(**valid_finding())

    assert finding.category == "bug"
    assert finding.severity == "high"
    assert finding.start_line == 15
    assert finding.end_line == 17


def test_valid_ai_review_response():
    response = AIReviewResponse(
        summary="Found one potential bug.",
        findings=[valid_finding()],
    )

    assert response.summary == "Found one potential bug."
    assert len(response.findings) == 1


def test_review_with_no_findings_is_valid():
    response = AIReviewResponse(
        summary="No issues found.",
        findings=[],
    )

    assert response.findings == []


@pytest.mark.parametrize(
    "category",
    ["invalid", "database", "", "security_issue"],
)
def test_invalid_category_is_rejected(category):
    data = valid_finding()
    data["category"] = category

    with pytest.raises(ValidationError):
        ReviewFindingInput(**data)


@pytest.mark.parametrize(
    "severity",
    ["urgent", "info", "blocker", ""],
)
def test_invalid_severity_is_rejected(severity):
    data = valid_finding()
    data["severity"] = severity

    with pytest.raises(ValidationError):
        ReviewFindingInput(**data)


def test_empty_title_is_rejected():
    data = valid_finding()
    data["title"] = "   "

    with pytest.raises(ValidationError):
        ReviewFindingInput(**data)


def test_invalid_line_range_is_rejected():
    data = valid_finding()
    data["start_line"] = 20
    data["end_line"] = 15

    with pytest.raises(ValidationError):
        ReviewFindingInput(**data)


@pytest.mark.parametrize("line", [0, -1, True, "15", 1.5])
def test_invalid_start_line_is_rejected(line):
    data = valid_finding()
    data["start_line"] = line

    with pytest.raises(ValidationError):
        ReviewFindingInput(**data)


def test_unexpected_finding_field_is_rejected():
    data = valid_finding()
    data["confidence"] = 0.95

    with pytest.raises(ValidationError):
        ReviewFindingInput(**data)


def test_unexpected_response_field_is_rejected():
    with pytest.raises(ValidationError):
        AIReviewResponse(
            summary="Review completed.",
            findings=[],
            extra_information="Unexpected field",
        )


def test_more_than_100_findings_are_rejected():
    with pytest.raises(ValidationError):
        AIReviewResponse(
            summary="Review completed.",
            findings=[valid_finding() for _ in range(101)],
        )
