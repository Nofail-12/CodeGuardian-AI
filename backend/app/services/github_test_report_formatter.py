
from uuid import UUID

from app.schemas.test_execution_report import TestExecutionReport


class GitHubTestReportFormatter:
    """Format a persisted test execution report for a GitHub PR comment."""

    MARKER_PREFIX = "<!-- codeguardian-test-report:"
    MAX_FAILURES = 10
    MAX_FAILURE_DETAILS = 1500

    @classmethod
    def format_report(
        cls,
        test_run_id: UUID,
        status: str,
        report: TestExecutionReport,
    ) -> str:
        marker = f"{cls.MARKER_PREFIX}{test_run_id} -->"

        total = report.total_tests
        pass_rate = (
            report.passed / total * 100
            if total
            else 0.0
        )

        status_label = status.upper().replace("_", " ")

        lines = [
            marker,
            "## CodeGuardian AI — Test Execution Report",
            "",
            f"**Status:** `{status_label}`",
            "",
            "| Metric | Result |",
            "|---|---:|",
            f"| Total tests | {report.total_tests} |",
            f"| Passed | {report.passed} |",
            f"| Failed | {report.failed} |",
            f"| Errors | {report.errors} |",
            f"| Skipped | {report.skipped} |",
            f"| Pass rate | {pass_rate:.2f}% |",
            f"| Duration | {report.duration_seconds:.2f}s |",
            "",
        ]

        if report.timed_out:
            lines.append("⚠️ **Execution timed out.**")

        if report.output_truncated:
            lines.append("⚠️ **Execution output was truncated.**")

        failures = [
            test
            for test in report.tests
            if test.outcome in {"failed", "error"}
        ]

        if failures:
            lines.extend([
                "",
                "### Failed tests",
                "",
            ])

            for test in failures[:cls.MAX_FAILURES]:
                lines.append(
                    f"- **{test.outcome.upper()}** — "
                    f"`{test.node_id}`"
                )

                if test.failure_details:
                    details = test.failure_details[
                        :cls.MAX_FAILURE_DETAILS
                    ]
                    lines.append(
                        f"  ```text\n{details}\n  ```"
                    )

            remaining = len(failures) - cls.MAX_FAILURES

            if remaining > 0:
                lines.append(
                    f"- ...and {remaining} more failing tests."
                )

        if report.collection_errors:
            lines.extend([
                "",
                "### Collection errors",
                "",
            ])

            for error in report.collection_errors[:cls.MAX_FAILURES]:
                details = error.details[:cls.MAX_FAILURE_DETAILS]

                lines.extend([
                    f"- **{error.node_id}**",
                    f"  ```text\n{details}\n  ```",
                ])

            remaining = (
                len(report.collection_errors) - cls.MAX_FAILURES
            )

            if remaining > 0:
                lines.append(
                    f"- ...and {remaining} more collection errors."
                )

        lines.extend([
            "",
            "---",
            "*Generated automatically by CodeGuardian AI.*",
        ])

        return "\n".join(lines)
