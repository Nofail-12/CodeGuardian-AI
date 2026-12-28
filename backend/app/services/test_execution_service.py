import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from pydantic import ValidationError, validator

from app.repositories.code_review_repository import CodeReviewRepository
from app.repositories.generated_test_repository import GeneratedTestRepository
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.repositories.test_run_repository import TestRunRepository
from app.schemas.ai_test_generation import GeneratedTestInput
from app.services.docker_test_execution_service import (
    DockerTestExecutionService,
)
from app.services.generated_test_validator import GeneratedTestValidator
from app.services.repository_source_staging_service import (
    RepositorySourceStagingError,
    RepositorySourceStagingService,
)
from app.services.sandbox_workspace_service import (
    SandboxWorkspaceError,
    SandboxWorkspaceService,
)

logger = logging.getLogger(__name__)


class TestExecutionServiceError(Exception):
    """Raised when test execution cannot be completed."""
    __test__ = False


class TestExecutionAccessError(Exception):
    """Raised when the user cannot access the requested review."""
    __test__ = False


class TestExecutionValidationError(Exception):
    """Raised when generated tests fail validation."""
    __test__ = False


class TestExecutionService:
    """Orchestrate secure execution of AI-generated tests."""
    __test__ = False

    def __init__(
        self,
        db: Session,
        *,
        source_service=None,
        workspace_service=None,
        docker_service=None,
        validator=None,
    ):
        self.db = db

        self.connection_repository = (
            GitHubOAuthConnectionRepository(db)
        )
        self.review_repository = CodeReviewRepository(db)
        self.generated_test_repository = GeneratedTestRepository(db)
        self.test_run_repository = TestRunRepository(db)

        self.source_service = (
            source_service
            if source_service is not None
            else RepositorySourceStagingService(db)
        )

        self.workspace_service = (
            workspace_service
            if workspace_service is not None
            else SandboxWorkspaceService()
        )

        self.docker_service = (
            docker_service
            if docker_service is not None
            else DockerTestExecutionService()
        )

        self.validator = (
            validator
            if validator is not None
            else GeneratedTestValidator()
        )

    async def execute_tests(
        self,
        user_id: UUID,
        review_id: UUID,
    ):
        """Execute generated tests for an owned code review."""


        connection = self.connection_repository.get_by_user_id(
            user_id
        )

        if connection is None:
            raise TestExecutionAccessError(
                "GitHub connection not found."
            )

        review = (
            self.review_repository.get_by_id_and_connection_id(
                review_id=review_id,
                connection_id=connection.id,
            )
        )

        if review is None:
            raise TestExecutionAccessError(
                "Code review not found or access denied."
            )

        generated_tests = (
            self.generated_test_repository.get_by_code_review_id(
                review.id
            )
        )

        if not generated_tests:
            raise TestExecutionServiceError(
                "No generated tests are available for execution."
            )

        try:
            validation_input = [
                GeneratedTestInput(
                    file_path=test.file_path,
                    test_code=test.test_code,
                )
                for test in generated_tests
            ]

            validation = self.validator.validate_batch(
                validation_input
            )

        except ValidationError as exc:
            raise TestExecutionValidationError(
                "Stored generated tests contain invalid data."
            ) from exc

        if not validation.is_valid:
            logger.warning(
                "Generated test validation rejected files: %s",
                validation.errors,
            )

            raise TestExecutionValidationError(
                "Generated tests failed safety validation."
            )

        try:
            test_run = self.test_run_repository.create(
                code_review_id=review.id,
                status="running",
            )
            test_run_id = test_run.id

            started_at = datetime.now(timezone.utc)

            self.test_run_repository.update(
                test_run,
                started_at=started_at,
            )

            self.db.commit()

        except Exception as exc:
            self.db.rollback()

            raise TestExecutionServiceError(
                "Unable to start test execution."
            ) from exc

        try:
            source_result = (
                await self.source_service.get_repository_source(
                    user_id=user_id,
                    pull_request_id=review.pull_request_id,
                )
            )

            workspace = self.workspace_service.create_workspace(
                source_files=source_result["files"],
                generated_tests=generated_tests,
            )

            try:
                execution_result = await self.docker_service.execute(
                    workspace.root_path
                )
            finally:
                workspace.cleanup()

            if execution_result.status not in {
                "passed",
                "failed",
                "error",
            }:
                raise TestExecutionServiceError(
                    "Docker returned an unsupported execution status."
                )
            completed_at = datetime.now(timezone.utc)

            execution_summary = (
                f"Execution status: {execution_result.status}\n"
                f"Execution time: "
                f"{execution_result.execution_time_seconds}s\n"
                f"Timed out: {execution_result.timed_out}\n"
                f"Output truncated: {execution_result.output_truncated}\n\n"
                f"STDOUT:\n{execution_result.stdout}\n\n"
                f"STDERR:\n{execution_result.stderr}"
            )

            self.test_run_repository.update(
                test_run,
                status=execution_result.status,
                exit_code=execution_result.exit_code,
                execution_summary=execution_summary,
                completed_at=completed_at,
                report=(
                    execution_result.report.model_dump(mode="json")
                    if execution_result.report is not None
                    else None
                ),
            )

            self.db.commit()
            self.db.refresh(test_run)

            return test_run

        except Exception as exc:
            self.db.rollback()
            cause = exc.__cause__

            logger.error(
                "Test execution failed: %s; reason: %s; cause: %s",
                type(exc).__name__,
                (
                    str(exc)
                    if isinstance(exc, RepositorySourceStagingError)
                    else "See exception cause"
                ),
                type(cause).__name__ if cause else "None",
            )

            test_run = self.test_run_repository.get_by_id(
                test_run_id
            )

            if test_run is not None:
                self.test_run_repository.update(
                    test_run,
                    status="error",
                    execution_summary=(
                        "Test execution could not be completed."
                    ),
                    completed_at=datetime.now(timezone.utc),
                )

                self.db.commit()

            if isinstance(
                exc,
                (
                    RepositorySourceStagingError,
                    SandboxWorkspaceError,
                ),
            ):
                raise TestExecutionServiceError(
                    "Unable to prepare the test execution environment."
                ) from exc

            if isinstance(exc, TestExecutionServiceError):
                raise

            raise TestExecutionServiceError(
                "Test execution failed unexpectedly."
            ) from exc
