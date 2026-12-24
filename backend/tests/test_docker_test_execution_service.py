
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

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

    assert kwargs["image"] == service.IMAGE_NAME
    assert kwargs["command"] == [
        "python",
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "-q",
        "/workspace/tests",
    ]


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