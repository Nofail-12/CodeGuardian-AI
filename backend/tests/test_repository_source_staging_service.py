
import pytest

from app.services.repository_source_staging_service import (
    RepositorySourceStagingError,
    RepositorySourceStagingService,
)


def make_blob(
    path="app/main.py",
    size=100,
    sha="a" * 40,
    mode="100644",
):
    return {
        "path": path,
        "mode": mode,
        "type": "blob",
        "sha": sha,
        "size": size,
    }


def make_tree(*entries, truncated=False):
    return {
        "truncated": truncated,
        "tree": list(entries),
    }


def test_select_valid_python_files():
    tree = make_tree(
        make_blob("app/main.py"),
        make_blob("app/services/user.py"),
        make_blob("README.md"),
    )

    result = RepositorySourceStagingService.select_source_files(tree)

    assert len(result) == 2
    assert result[0]["path"] == "app/main.py"
    assert result[1]["path"] == "app/services/user.py"


def test_skip_excluded_directories():
    tree = make_tree(
        make_blob(".venv/lib/site.py"),
        make_blob("node_modules/package/index.py"),
        make_blob("app/main.py"),
    )

    result = RepositorySourceStagingService.select_source_files(tree)

    assert [item["path"] for item in result] == ["app/main.py"]


def test_skip_sensitive_filenames():
    tree = make_tree(
        make_blob("app/.env.py"),
        make_blob("app/credentials.py"),
        make_blob("app/main.py"),
    )

    result = RepositorySourceStagingService.select_source_files(tree)

    assert [item["path"] for item in result] == ["app/main.py"]


@pytest.mark.parametrize(
    "path",
    [
        "../outside.py",
        "app/../outside.py",
        "/absolute/path.py",
        "app//main.py",
        "app/./main.py",
        "app\\main.py",
        "C:/outside.py",
        ".hidden/main.py",
        "app/.hidden.py",
        "",
    ],
)
def test_reject_unsafe_paths(path):
    tree = make_tree(make_blob(path))

    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(tree)


def test_reject_invalid_tree_response():
    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files([])


def test_reject_truncated_tree():
    tree = make_tree(make_blob(), truncated=True)

    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(tree)


def test_reject_missing_tree_entries():
    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(
            {"truncated": False}
        )


def test_reject_too_many_tree_entries():
    entries = [make_blob(f"app/file_{i}.py") for i in range(501)]

    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(
            make_tree(*entries)
        )


@pytest.mark.parametrize(
    "entry",
    [
        None,
        "invalid",
        {},
    ],
)
def test_reject_invalid_tree_entries(entry):
    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(
            make_tree(entry)
        )


@pytest.mark.parametrize(
    "mode,entry_type",
    [
        ("120000", "blob"),
        ("160000", "commit"),
        ("100644", "commit"),
        ("040000", "blob"),
    ],
)
def test_reject_symlinks_submodules_and_unsupported_entries(
    mode,
    entry_type,
):
    entry = make_blob()
    entry["mode"] = mode
    entry["type"] = entry_type

    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(
            make_tree(entry)
        )


@pytest.mark.parametrize(
    "size",
    [-1, True, "100", None],
)
def test_reject_invalid_file_sizes(size):
    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(
            make_tree(make_blob(size=size))
        )


@pytest.mark.parametrize(
    "sha",
    [
        "",
        "invalid",
        "g" * 40,
        "a" * 39,
        "a" * 41,
    ],
)
def test_reject_invalid_blob_shas(sha):
    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(
            make_tree(make_blob(sha=sha))
        )


def test_skip_individually_oversized_source_file():
    tree = make_tree(
        make_blob("app/large.py", size=1_000_001),
        make_blob("app/main.py"),
    )

    result = RepositorySourceStagingService.select_source_files(tree)

    assert [item["path"] for item in result] == ["app/main.py"]


def test_reject_source_exceeding_total_size_limit():
    entries = [
        make_blob(f"app/file_{i}.py", size=1_000_000)
        for i in range(6)
    ]

    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(
            make_tree(*entries)
        )


def test_reject_more_than_maximum_source_files():
    entries = [
        make_blob(f"app/file_{i}.py")
        for i in range(101)
    ]

    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(
            make_tree(*entries)
        )


def test_accept_executable_python_file():
    tree = make_tree(
        make_blob("scripts/run.py", mode="100755")
    )

    result = RepositorySourceStagingService.select_source_files(tree)

    assert len(result) == 1
    assert result[0]["mode"] == "100755"


def make_directory(path, sha="b" * 40):
    return {
        "path": path,
        "mode": "040000",
        "type": "tree",
        "sha": sha,
    }


def test_accept_valid_directory_entries():
    tree = make_tree(
        make_directory("app"),
        make_blob("app/main.py"),
    )

    result = RepositorySourceStagingService.select_source_files(tree)

    assert len(result) == 1
    assert result[0]["path"] == "app/main.py"


def test_skip_excluded_directory_entries():
    tree = make_tree(
        make_directory(".git"),
        make_directory(".venv"),
        make_blob(".venv/lib/site.py"),
        make_blob("app/main.py"),
    )

    result = RepositorySourceStagingService.select_source_files(tree)

    assert [item["path"] for item in result] == ["app/main.py"]


def test_reject_duplicate_paths():
    tree = make_tree(
        make_blob("app/main.py"),
        make_blob("app/main.py"),
    )

    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(tree)


def test_reject_case_insensitive_path_collisions():
    tree = make_tree(
        make_blob("app/Main.py"),
        make_blob("app/main.py"),
    )

    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(tree)


@pytest.mark.parametrize(
    "entry",
    [
        {
            "path": "app",
            "mode": "100644",
            "type": "tree",
            "sha": "b" * 40,
        },
        {
            "path": "app",
            "mode": "040000",
            "type": "tree",
            "sha": "invalid",
        },
        {
            "path": "app",
            "mode": "040000",
            "type": "tree",
        },
    ],
)
def test_reject_invalid_directory_entries(entry):
    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(
            make_tree(entry)
        )


def test_reject_duplicate_directory_and_file_paths():
    tree = make_tree(
        make_directory("app"),
        make_blob("app"),
    )

    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(tree)


def test_reject_unknown_hidden_directory():
    tree = make_tree(
        make_directory(".private"),
    )

    with pytest.raises(RepositorySourceStagingError):
        RepositorySourceStagingService.select_source_files(tree)
