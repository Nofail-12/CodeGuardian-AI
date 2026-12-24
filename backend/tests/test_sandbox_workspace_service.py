
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.sandbox_workspace_service import (
    SandboxWorkspaceError,
    SandboxWorkspaceService,
)


@pytest.fixture
def service():
    return SandboxWorkspaceService()


@pytest.fixture
def source_files():
    return [
        {
            "path": "app/main.py",
            "content": "def main():\n    return True\n",
        },
        {
            "path": "app/services/user.py",
            "content": "class UserService:\n    pass\n",
        },
    ]


@pytest.fixture
def generated_tests():
    return [
        SimpleNamespace(
            file_path="tests/test_main.py",
            test_code="def test_main():\n    assert True\n",
        ),
        SimpleNamespace(
            file_path="tests/services/test_user.py",
            test_code="def test_user():\n    assert True\n",
        ),
    ]


def test_create_workspace_preserves_directory_structure(
    service,
    source_files,
    generated_tests,
):
    with service.create_workspace(
        source_files,
        generated_tests,
    ) as workspace:
        assert (workspace.source_path / "app/main.py").is_file()
        assert (
            workspace.source_path / "app/services/user.py"
        ).is_file()

        assert (workspace.tests_path / "test_main.py").is_file()
        assert (
            workspace.tests_path / "services/test_user.py"
        ).is_file()


def test_workspace_contains_correct_file_contents(
    service,
    source_files,
    generated_tests,
):
    with service.create_workspace(
        source_files,
        generated_tests,
    ) as workspace:
        source_content = (
            workspace.source_path / "app/main.py"
        ).read_text(encoding="utf-8")

        test_content = (
            workspace.tests_path / "test_main.py"
        ).read_text(encoding="utf-8")

        assert source_content == source_files[0]["content"]
        assert test_content == generated_tests[0].test_code


def test_generated_tests_do_not_create_nested_tests_directory(
    service,
    source_files,
    generated_tests,
):
    with service.create_workspace(
        source_files,
        generated_tests,
    ) as workspace:
        assert not (workspace.tests_path / "tests").exists()


def test_workspace_cleanup_removes_temporary_directory(
    service,
    source_files,
    generated_tests,
):
    workspace = service.create_workspace(
        source_files,
        generated_tests,
    )

    root_path = workspace.root_path

    assert root_path.exists()

    workspace.cleanup()

    assert not root_path.exists()


def test_context_manager_cleans_up_workspace(
    service,
    source_files,
    generated_tests,
):
    with service.create_workspace(
        source_files,
        generated_tests,
    ) as workspace:
        root_path = workspace.root_path
        assert root_path.exists()

    assert not root_path.exists()


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "../outside.py",
        "app/../../outside.py",
        "/absolute/path.py",
        "app\\outside.py",
        "app//outside.py",
        "app/./outside.py",
        "app/.hidden.py",
        "app/file.py:stream",
        "app/file.py.",
        "app/file.py ",
    ],
)
def test_rejects_unsafe_source_paths(
    service,
    generated_tests,
    unsafe_path,
):
    source = [{"path": unsafe_path, "content": "print('unsafe')"}]

    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source, generated_tests)


def test_rejects_duplicate_source_paths(
    service,
    generated_tests,
):
    source = [
        {"path": "app/main.py", "content": "first"},
        {"path": "APP/MAIN.PY", "content": "second"},
    ]

    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source, generated_tests)


def test_rejects_non_python_source_files(
    service,
    generated_tests,
):
    source = [{"path": "app/config.json", "content": "{}"}]

    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source, generated_tests)


def test_rejects_generated_test_outside_tests_directory(
    service,
    source_files,
):
    tests = [
        SimpleNamespace(
            file_path="app/test_main.py",
            test_code="def test_main(): pass",
        )
    ]

    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source_files, tests)


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "tests/../outside.py",
        "tests/../../outside.py",
        "tests\\test_main.py",
        "tests//test_main.py",
        "tests/.hidden.py",
        "/tests/test_main.py",
    ],
)
def test_rejects_unsafe_generated_test_paths(
    service,
    source_files,
    unsafe_path,
):
    tests = [
        SimpleNamespace(
            file_path=unsafe_path,
            test_code="def test_main(): pass",
        )
    ]

    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source_files, tests)


def test_rejects_duplicate_generated_test_paths(
    service,
    source_files,
):
    tests = [
        SimpleNamespace(
            file_path="tests/test_main.py",
            test_code="def test_first(): pass",
        ),
        SimpleNamespace(
            file_path="tests/TEST_MAIN.PY",
            test_code="def test_second(): pass",
        ),
    ]

    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source_files, tests)


def test_rejects_empty_generated_test_list(
    service,
    source_files,
):
    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source_files, [])


def test_rejects_too_many_source_files(
    service,
    generated_tests,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "MAX_SOURCE_FILES",
        1,
    )

    source = [
        {"path": "app/one.py", "content": "pass"},
        {"path": "app/two.py", "content": "pass"},
    ]

    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source, generated_tests)


def test_rejects_source_file_exceeding_size_limit(
    service,
    generated_tests,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "MAX_SOURCE_FILE_SIZE",
        5,
    )

    source = [
        {"path": "app/main.py", "content": "123456"}
    ]

    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source, generated_tests)


def test_rejects_generated_test_exceeding_size_limit(
    service,
    source_files,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "MAX_GENERATED_TEST_SIZE",
        5,
    )

    tests = [
        SimpleNamespace(
            file_path="tests/test_main.py",
            test_code="123456",
        )
    ]

    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source_files, tests)


def test_rejects_workspace_exceeding_total_size_limit(
    service,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "MAX_TOTAL_WORKSPACE_SIZE",
        5,
    )

    source = [{"path": "app/main.py", "content": "123"}]
    tests = [
        SimpleNamespace(
            file_path="tests/test_main.py",
            test_code="456",
        )
    ]

    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(source, tests)


def test_rejects_invalid_source_file_structure(
    service,
    generated_tests,
):
    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(
            [{"path": "app/main.py"}],
            generated_tests,
        )


def test_rejects_invalid_generated_test_structure(
    service,
    source_files,
):
    with pytest.raises(SandboxWorkspaceError):
        service.create_workspace(
            source_files,
            [object()],
        )
