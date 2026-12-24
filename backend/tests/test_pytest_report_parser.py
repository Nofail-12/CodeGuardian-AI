
import json

import pytest

from app.schemas.test_execution_report import TestExecutionReport
from app.services.pytest_report_parser import (
    PytestReportParser,
    PytestReportParsingError,
)


@pytest.fixture
def valid_report():
    return {
        "duration": 0.25,
        "exitcode": 1,
        "summary": {
            "passed": 2,
            "failed": 1,
            "total": 3,
            "collected": 3,
        },
        "tests": [
            {
                "nodeid": "tests/test_sample.py::test_addition",
                "outcome": "passed",
                "setup": {"duration": 0.01, "outcome": "passed"},
                "call": {"duration": 0.02, "outcome": "passed"},
                "teardown": {"duration": 0.01, "outcome": "passed"},
            },
            {
                "nodeid": "tests/test_sample.py::test_string",
                "outcome": "passed",
                "setup": {"duration": 0.01, "outcome": "passed"},
                "call": {"duration": 0.02, "outcome": "passed"},
                "teardown": {"duration": 0.01, "outcome": "passed"},
            },
            {
                "nodeid": "tests/test_sample.py::test_failure",
                "outcome": "failed",
                "setup": {"duration": 0.01, "outcome": "passed"},
                "call": {
                    "duration": 0.05,
                    "outcome": "failed",
                    "longrepr": "AssertionError: expected 5",
                },
                "teardown": {"duration": 0.01, "outcome": "passed"},
            },
        ],
        "collectors": [],
    }


def test_parse_valid_report(valid_report):
    result = PytestReportParser.parse(
        json.dumps(valid_report).encode()
    )

    assert isinstance(result, TestExecutionReport)
    assert result.total_tests == 3
    assert result.passed == 2
    assert result.failed == 1
    assert result.errors == 0
    assert len(result.tests) == 3


def test_parse_failed_test_traceback(valid_report):
    result = PytestReportParser.parse(
        json.dumps(valid_report).encode()
    )

    failed_test = result.tests[2]

    assert failed_test.outcome == "failed"
    assert failed_test.failure_details == "AssertionError: expected 5"


def test_parse_test_duration(valid_report):
    result = PytestReportParser.parse(
        json.dumps(valid_report).encode()
    )

    assert result.tests[0].duration_seconds == pytest.approx(0.04)


def test_parse_skipped_test():
    report = {
        "duration": 0.1,
        "summary": {
            "passed": 1,
            "skipped": 1,
            "total": 2,
            "collected": 2,
        },
        "tests": [
            {
                "nodeid": "tests/test_sample.py::test_pass",
                "outcome": "passed",
                "call": {"duration": 0.01, "outcome": "passed"},
            },
            {
                "nodeid": "tests/test_sample.py::test_skipped",
                "outcome": "skipped",
                "setup": {
                    "duration": 0.01,
                    "outcome": "skipped",
                    "longrepr": "Skipped: Not implemented yet",
                },
            },
        ],
        "collectors": [],
    }

    result = PytestReportParser.parse(json.dumps(report).encode())

    assert result.passed == 1
    assert result.skipped == 1
    assert result.tests[1].failure_details == (
        "Skipped: Not implemented yet"
    )


def test_parse_collection_error():
    report = {
        "duration": 0.1,
        "summary": {"total": 0, "collected": 0},
        "tests": [],
        "collectors": [
            {
                "nodeid": "",
                "outcome": "passed",
                "result": [],
            },
            {
                "nodeid": "tests/test_broken.py",
                "outcome": "failed",
                "result": [],
                "longrepr": "SyntaxError: invalid syntax",
            },
        ],
    }

    result = PytestReportParser.parse(json.dumps(report).encode())

    assert result.total_tests == 0
    assert result.errors == 1
    assert len(result.collection_errors) == 1
    assert result.collection_errors[0].node_id == "tests/test_broken.py"


def test_parse_empty_report_rejected():
    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(b"")


def test_parse_invalid_json_rejected():
    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(b"{invalid json")


def test_parse_non_object_report_rejected():
    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(b"[]")


def test_parse_missing_summary_rejected():
    report = {
        "tests": [],
        "collectors": [],
    }

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(json.dumps(report).encode())


def test_parse_invalid_summary_count_rejected():
    report = {
        "duration": 0.1,
        "summary": {"passed": -1},
        "tests": [],
        "collectors": [],
    }

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(json.dumps(report).encode())


def test_parse_invalid_test_outcome_rejected():
    report = {
        "summary": {"total": 1},
        "tests": [
            {
                "nodeid": "tests/test_sample.py::test_example",
                "outcome": "unknown",
            }
        ],
        "collectors": [],
    }

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(json.dumps(report).encode())


def test_parse_invalid_test_duration_rejected():
    report = {
        "summary": {"total": 1},
        "tests": [
            {
                "nodeid": "tests/test_sample.py::test_example",
                "outcome": "passed",
                "call": {"duration": -1},
            }
        ],
        "collectors": [],
    }

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(json.dumps(report).encode())


def test_parse_invalid_report_duration_rejected():
    report = {
        "duration": "invalid",
        "summary": {},
        "tests": [],
        "collectors": [],
    }

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(json.dumps(report).encode())


def test_parse_non_bytes_rejected():
    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse("{}")


def test_parse_oversized_report_rejected():
    oversized = b" " * (PytestReportParser.MAX_REPORT_SIZE + 1)

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(oversized)


def test_parse_missing_optional_fields():
    report = {
        "summary": {},
    }

    result = PytestReportParser.parse(json.dumps(report).encode())

    assert result.total_tests == 0
    assert result.tests == []
    assert result.collection_errors == []
    assert result.duration_seconds == 0


def test_parse_multiple_collection_errors():
    report = {
        "summary": {"total": 0},
        "tests": [],
        "collectors": [
            {
                "nodeid": "tests/test_a.py",
                "outcome": "failed",
                "longrepr": "SyntaxError",
            },
            {
                "nodeid": "tests/test_b.py",
                "outcome": "failed",
                "longrepr": "ImportError",
            },
        ],
    }

    result = PytestReportParser.parse(json.dumps(report).encode())

    assert result.errors == 2
    assert len(result.collection_errors) == 2

def test_parse_nan_report_duration_rejected():
    report = {
        "duration": float("nan"),
        "summary": {},
        "tests": [],
        "collectors": [],
    }

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(json.dumps(report).encode())


def test_parse_infinite_phase_duration_rejected():
    report = {
        "summary": {"total": 1},
        "tests": [
            {
                "nodeid": "tests/test_sample.py::test_example",
                "outcome": "passed",
                "call": {"duration": float("inf")},
            }
        ],
        "collectors": [],
    }

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(json.dumps(report).encode())


def test_parse_non_string_failure_details_rejected():
    report = {
        "summary": {"total": 1, "failed": 1},
        "tests": [
            {
                "nodeid": "tests/test_sample.py::test_failure",
                "outcome": "failed",
                "call": {
                    "duration": 0.1,
                    "outcome": "failed",
                    "longrepr": {"message": "Invalid failure details"},
                },
            }
        ],
        "collectors": [],
    }

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(json.dumps(report).encode())


def test_parse_too_many_collection_errors_rejected():
    report = {
        "summary": {"total": 0},
        "tests": [],
        "collectors": [
            {
                "nodeid": f"tests/test_{index}.py",
                "outcome": "failed",
                "longrepr": "Collection failed",
            }
            for index in range(
                PytestReportParser.MAX_COLLECTION_ERRORS + 1
            )
        ],
    }

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(json.dumps(report).encode())


def test_parse_many_successful_collectors():
    report = {
        "summary": {"total": 0},
        "tests": [],
        "collectors": [
            {
                "nodeid": f"tests/test_{index}.py",
                "outcome": "passed",
                "result": [],
            }
            for index in range(150)
        ],
    }

    result = PytestReportParser.parse(json.dumps(report).encode())

    assert result.total_tests == 0
    assert result.errors == 0
    assert result.collection_errors == []


def test_parse_inconsistent_total_count_rejected(valid_report):
    valid_report["summary"]["total"] = 4

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(
            json.dumps(valid_report).encode()
        )


def test_parse_missing_individual_test_result_rejected(valid_report):
    valid_report["tests"].pop()

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(
            json.dumps(valid_report).encode()
        )


def test_parse_inconsistent_outcome_count_rejected(valid_report):
    valid_report["summary"]["passed"] = 1

    with pytest.raises(PytestReportParsingError):
        PytestReportParser.parse(
            json.dumps(valid_report).encode()
        )


def test_parse_collection_errors_without_test_results():
    report = {
        "duration": 0.1,
        "summary": {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "collected": 0,
        },
        "tests": [],
        "collectors": [
            {
                "nodeid": "tests/test_broken.py",
                "outcome": "failed",
                "longrepr": "SyntaxError",
            }
        ],
    }

    result = PytestReportParser.parse(
        json.dumps(report).encode()
    )

    assert result.total_tests == 0
    assert result.errors == 1
    assert len(result.collection_errors) == 1
