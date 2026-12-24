
import asyncio
import time
from pathlib import Path
from unittest import result

import docker
from docker.errors import DockerException

from app.core.config import get_settings
from app.schemas.test_execution import DockerTestExecutionResult


class DockerTestExecutionService:
    """Execute generated tests inside a restricted Docker container."""

    IMAGE_NAME = "codeguardian-test-runner:1.0.0"

    def __init__(self, docker_client=None):
        self.settings = get_settings()
        self.docker_client = docker_client

    async def execute(
        self,
        workspace_path: Path,
    ) -> DockerTestExecutionResult:
        """Run pytest without blocking the application's event loop."""

        return await asyncio.to_thread(
            self._execute_sync,
            workspace_path,
        )

    def _execute_sync(
        self,
        workspace_path: Path,
    ) -> DockerTestExecutionResult:
        container = None
        client = None
        owns_client = False
        started_at = time.monotonic()
        timed_out = False

        try:
            workspace_path = Path(workspace_path).resolve()

            if not workspace_path.is_dir():
                raise ValueError("Workspace directory does not exist.")

            owns_client = self.docker_client is None
            client = self.docker_client or docker.from_env()

            container = client.containers.create(
                image=self.IMAGE_NAME,
                command=[
                    "python",
                    "-m",
                    "pytest",
                    "-p",
                    "no:cacheprovider",
                    "-q",
                    "/workspace/tests",
                ],
                user="10001:10001",
                working_dir="/workspace",
                environment={
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONUNBUFFERED": "1",
                    "PYTHONPATH": "/workspace/source",
                    "HOME": "/tmp",
                    "TMPDIR": "/tmp",
                },
                volumes={
                    str(workspace_path): {
                        "bind": "/workspace",
                        "mode": "ro",
                    }
                },
                network_disabled=True,
                read_only=True,
                tmpfs={
                    "/tmp": "rw,noexec,nosuid,size=16m",
                },
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                mem_limit=self.settings.SANDBOX_MEMORY_LIMIT,
                nano_cpus=int(
                    self.settings.SANDBOX_CPU_LIMIT * 1_000_000_000
                ),
                pids_limit=self.settings.SANDBOX_PIDS_LIMIT,
                log_config=docker.types.LogConfig(
                    type="json-file",
                    config={
                        "max-size": "5m",
                        "max-file": "1",
                    },
                ),
                detach=True,
            )

            container.start()

            deadline = (
                time.monotonic()
                + self.settings.SANDBOX_EXECUTION_TIMEOUT_SECONDS
            )

            while True:
                container.reload()

                if container.status in {"exited", "dead"}:
                    break

                if time.monotonic() >= deadline:
                    timed_out = True

                    try:
                        container.stop(timeout=1)
                    except DockerException:
                        pass

                    break

                time.sleep(0.1)

            exit_code = None

            if not timed_out:
                result = container.wait()
                exit_code = result.get("StatusCode")

            stdout = container.logs(
                stdout=True,
                stderr=False,
            ) or b""

            stderr = container.logs(
                stdout=False,
                stderr=True,
            ) or b""

            combined_size = len(stdout) + len(stderr)
            max_output = self.settings.SANDBOX_MAX_OUTPUT_BYTES
            output_truncated = combined_size > max_output

            if output_truncated:
                stdout_budget = min(len(stdout), max_output)
                stderr_budget = max_output - stdout_budget

                stdout = stdout[:stdout_budget]
                stderr = stderr[:stderr_budget]

            execution_time = time.monotonic() - started_at

            if timed_out:
                status = "error"
            elif exit_code == 0:
                status = "passed"
            else:
                status = "failed"

            return DockerTestExecutionResult(
                status=status,
                exit_code=exit_code,
                stdout=stdout.decode("utf-8", errors="replace"),
                stderr=stderr.decode("utf-8", errors="replace"),
                execution_time_seconds=round(execution_time, 3),
                timed_out=timed_out,
                output_truncated=output_truncated,
            )

        except (DockerException, ValueError, OSError) as exc:
            return DockerTestExecutionResult(
                status="error",
                exit_code=None,
                stdout="",
                stderr=str(exc),
                execution_time_seconds=round(
                    time.monotonic() - started_at,
                    3,
                ),
                timed_out=timed_out,
                output_truncated=False,
            )

        finally:
            if container is not None:
                try:
                    container.remove(force=True)
                except DockerException:
                    pass

            if owns_client and client is not None:
                try:
                    client.close()
                except DockerException:
                    pass