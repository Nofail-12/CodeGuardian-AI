
import pytest

from uuid import uuid4
from unittest.mock import AsyncMock, patch

from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.user import User
from app.models.github_oauth_connection import GitHubOAuthConnection
from app.models.repository import Repository
from app.models.pull_request import PullRequest

from app.services.repository_source_staging_service import (
    RepositorySourceStagingError,
    RepositorySourceStagingService,
)

@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def setup_source_pull_request(db):
    user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"source_user_{uuid4().hex[:8]}",
    )
    db.add(user)
    db.flush()

    connection = GitHubOAuthConnection(
        user_id=user.id,
        encrypted_access_token="encrypted_test_token",
    )
    db.add(connection)
    db.flush()

    repository = Repository(
        github_repo_id=uuid4().int % 1_000_000_000 + 1,
        full_name="test-user/test-repo",
        default_branch="main",
        is_private=False,
        github_oauth_connection_id=connection.id,
    )
    db.add(repository)
    db.flush()

    pull_request = PullRequest(
        github_pr_id=uuid4().int % 1_000_000_000 + 1,
        pr_number=12,
        title="Add authentication",
        state="open",
        head_sha="a" * 40,
        base_sha="b" * 40,
        repository_id=repository.id,
    )
    db.add(pull_request)
    db.flush()

    return user, connection, repository, pull_request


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


def test_skip_unknown_hidden_directory():
    tree = make_tree(
        make_directory(".private"),
        make_blob(".private/secret.py"),
        make_blob("app/main.py"),
    )

    result = RepositorySourceStagingService.select_source_files(tree)

    assert [item["path"] for item in result] == ["app/main.py"]

def test_skip_hidden_python_files():
    tree = make_tree(
        make_blob(".hidden.py"),
        make_blob("app/.private.py"),
        make_blob("app/main.py"),
    )

    result = RepositorySourceStagingService.select_source_files(tree)

    assert [item["path"] for item in result] == ["app/main.py"]

@pytest.mark.anyio
async def test_get_repository_source_success(
    db,
    setup_source_pull_request,
):
    user, connection, repository, pull_request = setup_source_pull_request

    content = "def hello():\n    return 'Hello'\n"

    tree = make_tree(
        make_blob(
            path="app/main.py",
            size=len(content.encode("utf-8")),
        )
    )

    with (
        patch(
            "app.services.repository_source_staging_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.repository_source_staging_service.GitHubOAuthService.get_repository_git_tree",
            new_callable=AsyncMock,
            return_value=tree,
        ) as mock_tree,
        patch(
            "app.services.repository_source_staging_service.GitHubOAuthService.get_git_blob",
            new_callable=AsyncMock,
            return_value=content,
        ) as mock_blob,
    ):
        result = await RepositorySourceStagingService(
            db
        ).get_repository_source(
            user_id=user.id,
            pull_request_id=pull_request.id,
        )

    assert result["pull_request_id"] == str(pull_request.id)
    assert result["repository"] == "test-user/test-repo"
    assert result["head_sha"] == "a" * 40
    assert result["total_files"] == 1
    assert result["total_size"] == len(content.encode("utf-8"))

    assert result["files"][0]["path"] == "app/main.py"
    assert result["files"][0]["content"] == content

    mock_tree.assert_awaited_once()
    mock_blob.assert_awaited_once()

@pytest.mark.anyio
async def test_get_repository_source_rejects_missing_connection(db):
    user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"no_connection_{uuid4().hex[:8]}",
    )
    db.add(user)
    db.flush()

    with pytest.raises(
        RepositorySourceStagingError,
        match="GitHub OAuth connection not found",
    ):
        await RepositorySourceStagingService(
            db
        ).get_repository_source(
            user_id=user.id,
            pull_request_id=uuid4(),
        )

@pytest.mark.anyio
async def test_get_repository_source_rejects_other_user(
    db,
    setup_source_pull_request,
):
    user, connection, repository, pull_request = setup_source_pull_request

    other_user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"other_source_{uuid4().hex[:8]}",
    )
    db.add(other_user)
    db.flush()

    other_connection = GitHubOAuthConnection(
        user_id=other_user.id,
        encrypted_access_token="another_encrypted_token",
    )
    db.add(other_connection)
    db.flush()

    with pytest.raises(
        RepositorySourceStagingError,
        match="Pull request not found or access denied",
    ):
        await RepositorySourceStagingService(
            db
        ).get_repository_source(
            user_id=other_user.id,
            pull_request_id=pull_request.id,
        )

@pytest.mark.anyio
async def test_get_repository_source_rejects_invalid_repository_name(
    db,
    setup_source_pull_request,
):
    user, connection, repository, pull_request = setup_source_pull_request

    repository.full_name = "invalid/repository/name"
    db.flush()

    with pytest.raises(
        RepositorySourceStagingError,
        match="Stored repository name is invalid",
    ):
        await RepositorySourceStagingService(
            db
        ).get_repository_source(
            user_id=user.id,
            pull_request_id=pull_request.id,
        )
@pytest.mark.anyio
async def test_get_repository_source_rejects_invalid_head_sha(
    db,
    setup_source_pull_request,
):
    user, connection, repository, pull_request = setup_source_pull_request

    pull_request.head_sha = "invalid_sha"
    db.flush()

    with pytest.raises(
        RepositorySourceStagingError,
        match="invalid head commit SHA",
    ):
        await RepositorySourceStagingService(
            db
        ).get_repository_source(
            user_id=user.id,
            pull_request_id=pull_request.id,
        )

@pytest.mark.anyio
async def test_get_repository_source_handles_tree_failure(
    db,
    setup_source_pull_request,
):
    user, connection, repository, pull_request = setup_source_pull_request

    with (
        patch(
            "app.services.repository_source_staging_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.repository_source_staging_service.GitHubOAuthService.get_repository_git_tree",
            new_callable=AsyncMock,
            side_effect=RuntimeError("GitHub unavailable"),
        ),
    ):
        with pytest.raises(
            RepositorySourceStagingError,
            match="Unable to retrieve repository source",
        ):
            await RepositorySourceStagingService(
                db
            ).get_repository_source(
                user_id=user.id,
                pull_request_id=pull_request.id,
            )

@pytest.mark.anyio
async def test_get_repository_source_handles_blob_failure(
    db,
    setup_source_pull_request,
):
    user, connection, repository, pull_request = setup_source_pull_request

    tree = make_tree(make_blob())

    with (
        patch(
            "app.services.repository_source_staging_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.repository_source_staging_service.GitHubOAuthService.get_repository_git_tree",
            new_callable=AsyncMock,
            return_value=tree,
        ),
        patch(
            "app.services.repository_source_staging_service.GitHubOAuthService.get_git_blob",
            new_callable=AsyncMock,
            side_effect=RuntimeError("Blob unavailable"),
        ),
    ):
        with pytest.raises(
            RepositorySourceStagingError,
            match="Unable to retrieve repository source",
        ):
            await RepositorySourceStagingService(
                db
            ).get_repository_source(
                user_id=user.id,
                pull_request_id=pull_request.id,
            )

@pytest.mark.anyio
async def test_get_repository_source_rejects_blob_size_mismatch(
    db,
    setup_source_pull_request,
):
    user, connection, repository, pull_request = setup_source_pull_request

    tree = make_tree(
        make_blob(path="app/main.py", size=100)
    )

    with (
        patch(
            "app.services.repository_source_staging_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.repository_source_staging_service.GitHubOAuthService.get_repository_git_tree",
            new_callable=AsyncMock,
            return_value=tree,
        ),
        patch(
            "app.services.repository_source_staging_service.GitHubOAuthService.get_git_blob",
            new_callable=AsyncMock,
            return_value="short content",
        ),
    ):
        with pytest.raises(
            RepositorySourceStagingError,
            match="Retrieved source file size does not match Git tree",
        ):
            await RepositorySourceStagingService(
                db
            ).get_repository_source(
                user_id=user.id,
                pull_request_id=pull_request.id,
            )
