
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.services.test_execution_service import (
    TestExecutionAccessError,
    TestExecutionService,
    TestExecutionServiceError,
    TestExecutionValidationError,
)

from app.schemas.test_execution_report import (
    TestCaseReport,
    TestExecutionReport,
)


def create_generated_test(
    file_path="tests/test_example.py",
    test_code="def test_example():\n    assert 1 + 1 == 2\n",
):
    return SimpleNamespace(
        id=uuid4(),
        file_path=file_path,
        test_code=test_code,
        status="generated",
    )


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def mock_source_service():
    service = MagicMock()
    service.get_repository_source = AsyncMock(
        return_value={"files": []}
    )
    return service


@pytest.fixture
def mock_workspace():
    return SimpleNamespace(
        root_path="C:/temp/codeguardian-test",
        cleanup=MagicMock(),
    )


@pytest.fixture
def mock_workspace_service(mock_workspace):
    service = MagicMock()
    service.create_workspace.return_value = mock_workspace
    return service


@pytest.fixture
def mock_docker_service():
    service = MagicMock()
    service.execute = AsyncMock(
        return_value=SimpleNamespace(
            status="passed",
            exit_code=0,
            stdout="1 passed in 0.05s",
            stderr="",
            execution_time_seconds=0.05,
            timed_out=False,
            output_truncated=False,
            report=None,
        )
    )
    return service


@pytest.fixture
def service(
    mock_db,
    mock_source_service,
    mock_workspace_service,
    mock_docker_service,
):
    instance = TestExecutionService(
        mock_db,
        source_service=mock_source_service,
        workspace_service=mock_workspace_service,
        docker_service=mock_docker_service,
    )

    instance.connection_repository = MagicMock()
    instance.review_repository = MagicMock()
    instance.generated_test_repository = MagicMock()
    instance.test_run_repository = MagicMock()

    instance.connection_repository.get_by_user_id.return_value = (
        SimpleNamespace(id=uuid4())
    )

    instance.review_repository.get_by_id_and_connection_id.return_value = (
        SimpleNamespace(
            id=uuid4(),
            pull_request_id=uuid4(),
        )
    )

    instance.generated_test_repository.get_by_code_review_id.return_value = [
        create_generated_test()
    ]

    instance.test_run_repository.create.return_value = (
        SimpleNamespace(id=uuid4(), status="running")
    )

    return instance


@pytest.mark.anyio
async def test_execute_tests_fails_without_github_connection(
    service,
    mock_db,
    mock_source_service,
    mock_docker_service,
):
    service.connection_repository.get_by_user_id.return_value = None

    with pytest.raises(TestExecutionAccessError):
        await service.execute_tests(uuid4(), uuid4())

    service.review_repository.get_by_id_and_connection_id.assert_not_called()
    service.generated_test_repository.get_by_code_review_id.assert_not_called()
    service.test_run_repository.create.assert_not_called()
    mock_source_service.get_repository_source.assert_not_called()
    mock_docker_service.execute.assert_not_called()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_execute_tests_rejects_unowned_review(
    service,
    mock_db,
    mock_source_service,
    mock_docker_service,
):
    service.review_repository.get_by_id_and_connection_id.return_value = None

    with pytest.raises(TestExecutionAccessError):
        await service.execute_tests(uuid4(), uuid4())

    service.generated_test_repository.get_by_code_review_id.assert_not_called()
    service.test_run_repository.create.assert_not_called()
    mock_source_service.get_repository_source.assert_not_called()
    mock_docker_service.execute.assert_not_called()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_execute_tests_fails_without_generated_tests(
    service,
    mock_db,
    mock_source_service,
    mock_docker_service,
):
    service.generated_test_repository.get_by_code_review_id.return_value = []

    with pytest.raises(
        TestExecutionServiceError,
        match="No generated tests",
    ):
        await service.execute_tests(uuid4(), uuid4())

    service.test_run_repository.create.assert_not_called()
    mock_source_service.get_repository_source.assert_not_called()
    mock_docker_service.execute.assert_not_called()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_execute_tests_rejects_invalid_generated_tests(
    service,
    mock_db,
    mock_source_service,
    mock_docker_service,
):
    service.generated_test_repository.get_by_code_review_id.return_value = [
        create_generated_test(
            test_code="def test_invalid():\n    eval('1 + 1')\n"
        )
    ]

    with pytest.raises(TestExecutionValidationError):
        await service.execute_tests(uuid4(), uuid4())

    service.test_run_repository.create.assert_not_called()
    mock_source_service.get_repository_source.assert_not_called()
    mock_docker_service.execute.assert_not_called()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_execute_tests_success(
    service,
    mock_db,
    mock_source_service,
    mock_workspace_service,
    mock_workspace,
    mock_docker_service,
):
    user_id = uuid4()
    review = service.review_repository.get_by_id_and_connection_id.return_value
    connection = service.connection_repository.get_by_user_id.return_value
    generated_tests = (
        service.generated_test_repository.get_by_code_review_id.return_value
    )
    test_run = service.test_run_repository.create.return_value

    result = await service.execute_tests(
        user_id=user_id,
        review_id=review.id,
    )

    service.connection_repository.get_by_user_id.assert_called_once_with(
        user_id
    )

    service.review_repository.get_by_id_and_connection_id.assert_called_once_with(
        review_id=review.id,
        connection_id=connection.id,
    )

    service.generated_test_repository.get_by_code_review_id.assert_called_once_with(
        review.id
    )

    mock_source_service.get_repository_source.assert_awaited_once_with(
        user_id=user_id,
        pull_request_id=review.pull_request_id,
    )

    mock_workspace_service.create_workspace.assert_called_once_with(
        source_files=[],
        generated_tests=generated_tests,
    )

    mock_docker_service.execute.assert_awaited_once_with(
        mock_workspace.root_path
    )

    mock_workspace.cleanup.assert_called_once()

    assert result is test_run

    update_calls = (
        service.test_run_repository.update.call_args_list
    )

    assert len(update_calls) == 2

    final_update = update_calls[-1]
    assert final_update.kwargs["status"] == "passed"
    assert final_update.kwargs["exit_code"] == 0
    assert "1 passed in 0.05s" in final_update.kwargs[
        "execution_summary"
    ]
    assert final_update.kwargs["completed_at"] is not None

    assert mock_db.commit.call_count == 2
    mock_db.rollback.assert_not_called()
    mock_db.refresh.assert_called_once_with(test_run)


@pytest.mark.anyio
async def test_execute_tests_persists_structured_report(
    service,
    mock_docker_service,
):
    report = TestExecutionReport(
        total_tests=2,
        passed=1,
        failed=1,
        duration_seconds=0.25,
        tests=[
            TestCaseReport(
                node_id="tests/test_example.py::test_success",
                outcome="passed",
                duration_seconds=0.10,
            ),
            TestCaseReport(
                node_id="tests/test_example.py::test_failure",
                outcome="failed",
                duration_seconds=0.15,
                failure_details="AssertionError: expected 2, got 1",
            ),
        ],
    )

    mock_docker_service.execute.return_value = SimpleNamespace(
        status="failed",
        exit_code=1,
        stdout="1 passed, 1 failed",
        stderr="",
        execution_time_seconds=0.25,
        timed_out=False,
        output_truncated=False,
        report=report,
    )

    await service.execute_tests(uuid4(), uuid4())

    final_update = service.test_run_repository.update.call_args_list[-1]

    assert final_update.kwargs["report"] == report.model_dump(mode="json")
    assert final_update.kwargs["report"]["total_tests"] == 2
    assert final_update.kwargs["report"]["tests"][1]["failure_details"] == (
        "AssertionError: expected 2, got 1"
    )


@pytest.mark.anyio
async def test_execute_tests_persists_failed_test_result(
    service,
    mock_db,
    mock_workspace,
    mock_docker_service,
):
    mock_docker_service.execute.return_value = SimpleNamespace(
        status="failed",
        exit_code=1,
        stdout="1 failed",
        stderr="AssertionError",
        execution_time_seconds=0.08,
        timed_out=False,
        output_truncated=False,
        report=None,
    )

    test_run = service.test_run_repository.create.return_value

    result = await service.execute_tests(uuid4(), uuid4())

    assert result is test_run

    final_update = (
        service.test_run_repository.update.call_args_list[-1]
    )

    assert final_update.kwargs["status"] == "failed"
    assert final_update.kwargs["exit_code"] == 1
    assert "AssertionError" in final_update.kwargs[
        "execution_summary"
    ]

    assert mock_db.commit.call_count == 2
    mock_db.rollback.assert_not_called()
    mock_workspace.cleanup.assert_called_once()


@pytest.mark.anyio
async def test_execute_tests_persists_timed_out_result(
    service,
    mock_db,
    mock_workspace,
    mock_docker_service,
):
    mock_docker_service.execute.return_value = SimpleNamespace(
        status="error",
        exit_code=None,
        stdout="",
        stderr="Execution timed out.",
        execution_time_seconds=30.0,
        timed_out=True,
        output_truncated=False,
        report=None,
    )

    await service.execute_tests(uuid4(), uuid4())

    final_update = (
        service.test_run_repository.update.call_args_list[-1]
    )

    assert final_update.kwargs["status"] == "error"
    assert final_update.kwargs["exit_code"] is None
    assert "Timed out: True" in final_update.kwargs[
        "execution_summary"
    ]

    assert mock_db.commit.call_count == 2
    mock_db.rollback.assert_not_called()
    mock_workspace.cleanup.assert_called_once()


@pytest.mark.anyio
async def test_execute_tests_handles_source_retrieval_failure(
    service,
    mock_db,
    mock_source_service,
    mock_workspace_service,
    mock_docker_service,
):
    from app.services.repository_source_staging_service import (
        RepositorySourceStagingError,
    )

    mock_source_service.get_repository_source.side_effect = (
        RepositorySourceStagingError("GitHub source unavailable.")
    )

    with pytest.raises(
        TestExecutionServiceError,
        match="Unable to prepare",
    ):
        await service.execute_tests(uuid4(), uuid4())

    final_update = service.test_run_repository.update.call_args_list[-1]

    assert final_update.kwargs["status"] == "error"
    assert final_update.kwargs["completed_at"] is not None

    mock_workspace_service.create_workspace.assert_not_called()
    mock_docker_service.execute.assert_not_called()

    assert mock_db.commit.call_count == 2
    assert mock_db.rollback.call_count == 1


@pytest.mark.anyio
async def test_execute_tests_handles_workspace_preparation_failure(
    service,
    mock_db,
    mock_workspace_service,
    mock_docker_service,
):
    from app.services.sandbox_workspace_service import (
        SandboxWorkspaceError,
    )

    mock_workspace_service.create_workspace.side_effect = (
        SandboxWorkspaceError("Unsafe workspace.")
    )

    with pytest.raises(
        TestExecutionServiceError,
        match="Unable to prepare",
    ):
        await service.execute_tests(uuid4(), uuid4())

    final_update = service.test_run_repository.update.call_args_list[-1]

    assert final_update.kwargs["status"] == "error"
    assert final_update.kwargs["completed_at"] is not None

    mock_docker_service.execute.assert_not_called()

    assert mock_db.commit.call_count == 2
    assert mock_db.rollback.call_count == 1


@pytest.mark.anyio
async def test_execute_tests_handles_docker_execution_exception(
    service,
    mock_db,
    mock_workspace,
    mock_docker_service,
):
    mock_docker_service.execute.side_effect = RuntimeError(
        "Docker engine unavailable."
    )

    with pytest.raises(
        TestExecutionServiceError,
        match="Test execution failed unexpectedly",
    ):
        await service.execute_tests(uuid4(), uuid4())

    final_update = service.test_run_repository.update.call_args_list[-1]

    assert final_update.kwargs["status"] == "error"
    assert final_update.kwargs["completed_at"] is not None

    mock_workspace.cleanup.assert_called_once()

    assert mock_db.commit.call_count == 2
    assert mock_db.rollback.call_count == 1


@pytest.mark.anyio
async def test_execute_tests_rejects_unsupported_docker_status(
    service,
    mock_db,
    mock_workspace,
    mock_docker_service,
):
    mock_docker_service.execute.return_value = SimpleNamespace(
        status="unexpected",
        exit_code=0,
        stdout="",
        stderr="",
        execution_time_seconds=0.1,
        timed_out=False,
        output_truncated=False,
        report=None,
    )

    with pytest.raises(
        TestExecutionServiceError,
        match="unsupported execution status",
    ):
        await service.execute_tests(uuid4(), uuid4())

    final_update = service.test_run_repository.update.call_args_list[-1]

    assert final_update.kwargs["status"] == "error"
    assert final_update.kwargs["completed_at"] is not None

    mock_workspace.cleanup.assert_called_once()

    assert mock_db.commit.call_count == 2
    assert mock_db.rollback.call_count == 1


@pytest.mark.anyio
async def test_execute_tests_handles_initial_commit_failure(
    service,
    mock_db,
    mock_source_service,
    mock_docker_service,
):
    mock_db.commit.side_effect = RuntimeError(
        "Database unavailable."
    )

    with pytest.raises(
        TestExecutionServiceError,
        match="Unable to start test execution",
    ):
        await service.execute_tests(uuid4(), uuid4())

    mock_db.rollback.assert_called_once()
    mock_source_service.get_repository_source.assert_not_called()
    mock_docker_service.execute.assert_not_called()

    service.test_run_repository.update.assert_called_once()
