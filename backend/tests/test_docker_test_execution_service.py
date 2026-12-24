
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import json


import pytest
from docker.errors import DockerException

import app.services.docker_test_execution_service as docker_service_module

from app.services.docker_test_execution_service import (
    DockerTestExecutionService,
)




class FakeContainer:
    def __init__(
        self,
        exit_code=0,
        stdout=b"2 passed",
        stderr=b"",
        status="exited",
    ):
        self.status = status
        self.report_output = b""
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr
        self.start = MagicMock()
        self.stop = MagicMock(side_effect=self._stop)
        self.remove = MagicMock()
        self.reload = MagicMock(side_effect=self._reload)
        self.wait = MagicMock(
            return_value={"StatusCode": exit_code}
        )
        self.logs = MagicMock(side_effect=self._get_logs)


    def _get_logs(self, stdout=True, stderr=True):
        if stdout and not stderr:
            return self.stdout

        if stderr and not stdout:
            return self.stderr

        return self.stdout + self.stderr

    def _reload(self):
        return None

    def _stop(self, timeout=None):
        self.status = "exited"


    def exec_run(self, command):
        if command == ["test", "-f", "/tmp/pytest-finished"]:
            return SimpleNamespace(exit_code=0, output=b"")

        if command == ["cat", "/tmp/pytest-exit-code"]:
            return SimpleNamespace(
                exit_code=0,
                output=str(self.exit_code).encode("utf-8"),
            )

        if command == ["touch", "/tmp/pytest-release"]:
            return SimpleNamespace(exit_code=0, output=b"")

        if (
            isinstance(command, list)
            and len(command) == 3
            and command[0] == "python"
            and command[1] == "-c"
        ):
            return SimpleNamespace(
                exit_code=0,
                output=self.report_output,
            )

        return SimpleNamespace(exit_code=1, output=b"")


@pytest.fixture
def settings(monkeypatch):
    configured = SimpleNamespace(
        SANDBOX_EXECUTION_TIMEOUT_SECONDS=30,
        SANDBOX_MEMORY_LIMIT="256m",
        SANDBOX_CPU_LIMIT=0.5,
        SANDBOX_PIDS_LIMIT=64,
        SANDBOX_MAX_OUTPUT_BYTES=1_000_000,
    )

    monkeypatch.setattr(
        docker_service_module,
        "get_settings",
        lambda: configured,
    )

    return configured


@pytest.fixture
def workspace_path(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "source").mkdir()
    (workspace / "tests").mkdir()
    (workspace / "tests" / "test_example.py").write_text(
        "def test_example(): assert True",
        encoding="utf-8",
    )
    return workspace


@pytest.fixture
def fake_container():
    return FakeContainer()


@pytest.fixture
def docker_client(fake_container):
    client = MagicMock()
    client.containers.create.return_value = fake_container
    return client


@pytest.fixture
def service(settings, docker_client):
    return DockerTestExecutionService(
        docker_client=docker_client
    )


def test_successful_execution(
    service,
    workspace_path,
    fake_container,
):
    result = service._execute_sync(workspace_path)

    assert result.status == "passed"
    assert result.exit_code == 0
    assert result.stdout == "2 passed"
    assert result.timed_out is False
    assert result.output_truncated is False
    fake_container.remove.assert_called_once_with(force=True)


def test_failed_execution(
    service,
    workspace_path,
    fake_container,
):
    fake_container.exit_code = 1
    fake_container.wait.return_value = {"StatusCode": 1}

    result = service._execute_sync(workspace_path)

    assert result.status == "failed"
    assert result.exit_code == 1
    fake_container.remove.assert_called_once_with(force=True)


def test_container_uses_required_security_settings(
    service,
    workspace_path,
    docker_client,
):
    service._execute_sync(workspace_path)

    kwargs = docker_client.containers.create.call_args.kwargs

    assert kwargs["network_disabled"] is True
    assert kwargs["read_only"] is True
    assert kwargs["user"] == "10001:10001"
    assert kwargs["cap_drop"] == ["ALL"]
    assert kwargs["security_opt"] == [
        "no-new-privileges:true"
    ]
    assert kwargs["mem_limit"] == "256m"
    assert kwargs["nano_cpus"] == 500_000_000
    assert kwargs["pids_limit"] == 64


def test_workspace_is_mounted_read_only(
    service,
    workspace_path,
    docker_client,
):
    service._execute_sync(workspace_path)

    volumes = docker_client.containers.create.call_args.kwargs[
        "volumes"
    ]

    mount = volumes[str(workspace_path.resolve())]

    assert mount["bind"] == "/workspace"
    assert mount["mode"] == "ro"


def test_container_uses_expected_image_and_command(
    service,
    workspace_path,
    docker_client,
):
    service._execute_sync(workspace_path)

    kwargs = docker_client.containers.create.call_args.kwargs

    command = kwargs["command"]

    assert command[:2] == ["sh", "-c"]

    shell_script = command[2]

    assert "python -m pytest" in shell_script
    assert "-p no:cacheprovider" in shell_script
    assert "--json-report" in shell_script
    assert "--json-report-file=/tmp/report.json" in shell_script
    assert "/workspace/tests" in shell_script
    assert "pytest-finished" in shell_script
    assert "pytest-release" in shell_script


def test_container_uses_source_directory_in_python_path(
    service,
    workspace_path,
    docker_client,
):
    service._execute_sync(workspace_path)

    environment = docker_client.containers.create.call_args.kwargs[
        "environment"
    ]

    assert environment["PYTHONPATH"] == "/workspace/source"


def test_output_is_truncated(
    service,
    workspace_path,
    fake_container,
    settings,
):
    settings.SANDBOX_MAX_OUTPUT_BYTES = 5
    fake_container.stdout = b"1234"
    fake_container.stderr = b"5678"
    fake_container.stdout = b"1234"
    fake_container.stderr = b"5678"

    result = service._execute_sync(workspace_path)

    assert result.output_truncated is True
    assert len(result.stdout.encode()) + len(
        result.stderr.encode()
    ) == 5


def test_invalid_workspace_returns_error(
    service,
    tmp_path,
    docker_client,
):
    result = service._execute_sync(tmp_path / "missing")

    assert result.status == "error"
    assert result.exit_code is None
    docker_client.containers.create.assert_not_called()


def test_docker_connection_failure_returns_error(
    workspace_path,
    settings,
    monkeypatch,
):
    monkeypatch.setattr(
        docker_service_module.docker,
        "from_env",
        MagicMock(side_effect=DockerException("Docker unavailable")),
    )

    service = DockerTestExecutionService()

    result = service._execute_sync(workspace_path)

    assert result.status == "error"
    assert "Docker unavailable" in result.stderr


def test_container_creation_failure_returns_error(
    workspace_path,
    settings,
):
    client = MagicMock()
    client.containers.create.side_effect = DockerException(
        "Container creation failed"
    )

    service = DockerTestExecutionService(client)

    result = service._execute_sync(workspace_path)

    assert result.status == "error"
    assert "Container creation failed" in result.stderr


def test_container_start_failure_still_removes_container(
    service,
    workspace_path,
    fake_container,
):
    fake_container.start.side_effect = DockerException(
        "Container start failed"
    )

    result = service._execute_sync(workspace_path)

    assert result.status == "error"
    fake_container.remove.assert_called_once_with(force=True)


def test_container_is_removed_when_log_retrieval_fails(
    service,
    workspace_path,
    fake_container,
):
    fake_container.logs.side_effect = DockerException(
        "Log retrieval failed"
    )

    result = service._execute_sync(workspace_path)

    assert result.status == "error"
    fake_container.remove.assert_called_once_with(force=True)


def test_execution_timeout_stops_and_removes_container(
    workspace_path,
    settings,
    monkeypatch,
):
    settings.SANDBOX_EXECUTION_TIMEOUT_SECONDS = 1

    container = FakeContainer(status="running")
    monkeypatch.setattr(
        container,
        "exec_run",
        lambda command: SimpleNamespace(
            exit_code=1,
            output=b"",
        ),
    )

    def reload_running():
        container.status = "running"

    container.reload.side_effect = reload_running

    client = MagicMock()
    client.containers.create.return_value = container

    service = DockerTestExecutionService(client)

    clock = [0.0]

    def fake_monotonic():
        return clock[0]

    def fake_sleep(seconds):
        clock[0] += 0.5

    monkeypatch.setattr(
        docker_service_module.time,
        "monotonic",
        fake_monotonic,
    )
    monkeypatch.setattr(
        docker_service_module.time,
        "sleep",
        fake_sleep,
    )

    result = service._execute_sync(workspace_path)

    assert result.status == "error"
    assert result.timed_out is True
    container.stop.assert_called_once_with(timeout=1)
    container.remove.assert_called_once_with(force=True)


def test_execution_runs_in_worker_thread(
    service,
    workspace_path,
    monkeypatch,
):
    async def fake_to_thread(function, *args):
        assert function == service._execute_sync
        assert args == (workspace_path,)
        return SimpleNamespace(status="passed")

    monkeypatch.setattr(
        docker_service_module.asyncio,
        "to_thread",
        fake_to_thread,
    )

    import asyncio

    result = asyncio.run(service.execute(workspace_path))

    assert result.status == "passed"


def test_execution_time_is_reported(
    service,
    workspace_path,
):
    result = service._execute_sync(workspace_path)

    assert result.execution_time_seconds >= 0

def test_internally_created_docker_client_is_closed(
    workspace_path,
    settings,
    monkeypatch,
):
    client = MagicMock()
    client.containers.create.return_value = FakeContainer()

    monkeypatch.setattr(
        docker_service_module.docker,
        "from_env",
        MagicMock(return_value=client),
    )

    service = DockerTestExecutionService()

    result = service._execute_sync(workspace_path)

    assert result.status == "passed"
    client.close.assert_called_once()


def test_injected_docker_client_is_not_closed(
    service,
    workspace_path,
    docker_client,
):
    result = service._execute_sync(workspace_path)

    assert result.status == "passed"
    docker_client.close.assert_not_called()

def test_execute_tests_parses_json_report(
    service,
    workspace_path,
    fake_container,
):
    report_data = {
        "summary": {
            "total": 1,
            "passed": 1,
            "failed": 0,
            "skipped": 0,
            "collected": 1,
        },
        "duration": 0.25,
        "tests": [
            {
                "nodeid": "tests/test_example.py::test_example",
                "outcome": "passed",
                "setup": {
                    "duration": 0.01,
                    "outcome": "passed",
                },
                "call": {
                    "duration": 0.02,
                    "outcome": "passed",
                },
                "teardown": {
                    "duration": 0.01,
                    "outcome": "passed",
                },
            }
        ],
        "collectors": [],
    }

    fake_container.report_output = json.dumps(
        report_data
    ).encode("utf-8")

    result = service._execute_sync(workspace_path)

    assert result.status == "passed"
    assert result.report is not None
    assert result.report.total_tests == 1
    assert result.report.passed == 1
    assert result.report.failed == 0
    assert result.report.tests[0].node_id == (
        "tests/test_example.py::test_example"
    )
    assert result.report.tests[0].outcome == "passed"


def test_report_metadata_reflects_output_truncation(
    service,
    fake_container,
    workspace_path,
    monkeypatch,
):
    from app.schemas.test_execution_report import TestExecutionReport

    report = TestExecutionReport(
        total_tests=1,
        passed=1,
    )

    monkeypatch.setattr(
        service,
        "_retrieve_report",
        lambda container: report,
    )

    service.settings.SANDBOX_MAX_OUTPUT_BYTES = 1024

    fake_container.stdout = b"x" * 1100

    result = service._execute_sync(workspace_path)

    assert result.output_truncated is True
    assert result.report is not None
    assert result.report.output_truncated is True
    assert result.report.timed_out is False


def test_report_metadata_reflects_execution_timeout(
    service,
    fake_container,
    workspace_path,
    monkeypatch,
):
    from app.schemas.test_execution_report import TestExecutionReport

    report = TestExecutionReport(
        total_tests=1,
        passed=1,
    )

    monkeypatch.setattr(
        service,
        "_retrieve_report",
        lambda container: report,
    )

    def timeout_reload():
        return None

    fake_container.exec_run = MagicMock(
        side_effect=[
            SimpleNamespace(exit_code=1, output=b""),
        ]
    )

    service.settings.SANDBOX_EXECUTION_TIMEOUT_SECONDS = 0

    result = service._execute_sync(workspace_path)

    assert result.timed_out is True
    assert result.report is None


def test_report_retrieval_returns_none_when_report_is_missing(
    service,
    fake_container,
):
    fake_container.exec_run = MagicMock(
        return_value=SimpleNamespace(
            exit_code=1,
            output=b"",
        )
    )

    assert service._retrieve_report(fake_container) is None


def test_report_retrieval_returns_none_for_invalid_json(
    service,
    fake_container,
):
    fake_container.exec_run = MagicMock(
        return_value=SimpleNamespace(
            exit_code=0,
            output=b"not valid json",
        )
    )

    assert service._retrieve_report(fake_container) is None


def test_report_retrieval_returns_none_for_oversized_report(
    service,
    fake_container,
):
    fake_container.exec_run = MagicMock(
        return_value=SimpleNamespace(
            exit_code=0,
            output=b"x" * (
                service.settings.SANDBOX_MAX_OUTPUT_BYTES + 1
            ),
        )
    )

    assert service._retrieve_report(fake_container) is None


def test_report_retrieval_returns_none_when_docker_exec_fails(
    service,
    fake_container,
):
    fake_container.exec_run = MagicMock(
        side_effect=DockerException("Container exec failed")
    )

    assert service._retrieve_report(fake_container) is None
