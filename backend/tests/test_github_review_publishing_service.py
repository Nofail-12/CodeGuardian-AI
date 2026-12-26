
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import IntegrityError
import httpx

from app.schemas.github_review import GitHubReviewComment
from app.services.github_review_publishing_service import (
    GitHubReviewPublishingService,
    GitHubReviewPublishingAccessError,
    GitHubReviewPublishingValidationError,
    GitHubReviewPublishingServiceError,
)

from app.schemas.github_review import (
    GitHubReviewComment,
    GitHubReviewRequest,
)


def build_service():
    diff_service = MagicMock()
    diff_service.get_pull_request_diff = AsyncMock()

    service = GitHubReviewPublishingService(
        db=MagicMock(),
        diff_service=diff_service,
        github_service=MagicMock(),
    )

    service.publication_repository = MagicMock()
    service.finding_repository = MagicMock()
    service.connection_repository = MagicMock()
    service.review_repository = MagicMock()

    return service


def build_finding(
    *,
    file_path="app/main.py",
    start_line=5,
    end_line=None,
):
    return SimpleNamespace(
        category="bug",
        severity="high",
        title="Potential bug",
        description="This code may produce an incorrect result.",
        file_path=file_path,
        start_line=start_line,
        end_line=end_line,
    )


def build_diff():
    return {
        "files": [
            {
                "filename": "app/main.py",
                "status": "modified",
                "additions": 2,
                "deletions": 0,
                "changes": 2,
                "patch": (
                    "@@ -3,0 +4,2 @@\n"
                    "+result = calculate()\n"
                    "+print(result)\n"
                ),
            }
        ]
    }


def test_build_github_review_comments_maps_valid_finding():
    service = build_service()
    review = SimpleNamespace(
        id=uuid4(),
        summary="Review completed successfully.",
    )

    service.finding_repository.get_by_code_review_id.return_value = [
        build_finding(start_line=4)
    ]

    comments = service._build_github_review_comments(
        review=review,
        diff=build_diff(),
    )

    assert len(comments) == 1
    assert isinstance(comments[0], GitHubReviewComment)
    assert comments[0].path == "app/main.py"
    assert comments[0].line == 4
    assert comments[0].side == "RIGHT"
    assert "[HIGH] Potential bug" in comments[0].body

    service.finding_repository.get_by_code_review_id.assert_called_once_with(
        review.id
    )


def test_build_github_review_comments_maps_multiline_finding():
    service = build_service()
    review = SimpleNamespace(
        id=uuid4(),
        summary="Review completed successfully.",
    )

    service.finding_repository.get_by_code_review_id.return_value = [
        build_finding(start_line=4, end_line=5)
    ]

    comments = service._build_github_review_comments(
        review=review,
        diff=build_diff(),
    )

    assert len(comments) == 1
    assert comments[0].start_line == 4
    assert comments[0].line == 5
    assert comments[0].start_side == "RIGHT"


def test_build_github_review_comments_rejects_finding_outside_diff():
    service = build_service()
    review = SimpleNamespace(
        id=uuid4(),
        summary="Review completed successfully.",
    )

    service.finding_repository.get_by_code_review_id.return_value = [
        build_finding(file_path="app/other.py", start_line=4)
    ]

    with pytest.raises(ValueError):
        service._build_github_review_comments(
            review=review,
            diff=build_diff(),
        )


def test_build_github_review_comments_blocks_skipped_files():
    service = build_service()
    review = SimpleNamespace(
        id=uuid4(),
        summary="Review completed successfully.",
    )

    service.finding_repository.get_by_code_review_id.return_value = [
        build_finding(start_line=4)
    ]

    diff = build_diff()
    diff["files"][0]["patch"] = None

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="safely processed",
    ):
        service._build_github_review_comments(
            review=review,
            diff=diff,
        )


@pytest.mark.parametrize(
    ("full_name", "expected"),
    [
        ("octocat/Hello-World", ("octocat", "Hello-World")),
        ("Nofail-12/CodeGuardian-AI", ("Nofail-12", "CodeGuardian-AI")),
        ("owner/repo.name", ("owner", "repo.name")),
    ],
)
def test_parse_repository_full_name_valid(full_name, expected):
    assert (
        GitHubReviewPublishingService._parse_repository_full_name(
            full_name
        )
        == expected
    )


@pytest.mark.parametrize(
    "full_name",
    [
        "",
        "owner",
        "/repo",
        "owner/",
        "owner/repo/extra",
        "owner with spaces/repo",
        "owner/repo name",
        "../repo",
        "owner/..",
        None,
        123,
    ],
)
def test_parse_repository_full_name_rejects_invalid_values(full_name):
    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="Invalid repository identity",
    ):
        GitHubReviewPublishingService._parse_repository_full_name(
            full_name
        )


def test_build_github_review_payload():
    service = build_service()

    review = SimpleNamespace(
        reviewed_head_sha="a" * 40,
        summary="Potential bugs were found.",
    )

    comments = [
        GitHubReviewComment(
            path="app/main.py",
            body="**[HIGH] Potential bug**\n\nCheck this code.",
            line=4,
            side="RIGHT",
        )
    ]

    payload = service._build_github_review_payload(
        review=review,
        comments=comments,
    )

    assert payload["commit_id"] == "a" * 40
    assert payload["body"] == "Potential bugs were found."
    assert payload["event"] == "COMMENT"
    assert len(payload["comments"]) == 1
    assert payload["comments"][0]["path"] == "app/main.py"
    assert payload["comments"][0]["line"] == 4


def test_build_github_review_payload_rejects_missing_summary():
    service = build_service()

    review = SimpleNamespace(
        reviewed_head_sha="a" * 40,
        summary=None,
    )

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="valid summary",
    ):
        service._build_github_review_payload(
            review=review,
            comments=[],
        )


def test_build_github_review_payload_rejects_invalid_commit_sha():
    service = build_service()

    review = SimpleNamespace(
        reviewed_head_sha="invalid",
        summary="Review completed.",
    )

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="GitHub review payload failed validation.",
    ):
        service._build_github_review_payload(
            review=review,
            comments=[],
        )


@pytest.mark.anyio
async def test_prepare_github_review():
    service = build_service()
    user_id = uuid4()

    review = SimpleNamespace(
        id=uuid4(),
        pull_request_id=uuid4(),
        reviewed_head_sha="a" * 40,
        summary="Potential bugs were found.",
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="octocat/Hello-World"
            ),
        ),
    )

    diff = {
        "head_sha": "a" * 40,
        "files": [
            {
                "filename": "app/main.py",
                "status": "modified",
                "additions": 2,
                "deletions": 0,
                "changes": 2,
                "patch": (
                    "@@ -3,0 +4,2 @@\n"
                    "+result = calculate()\n"
                    "+print(result)\n"
                ),
            }
        ],
    }

    service.diff_service.get_pull_request_diff.return_value = diff

    service.finding_repository.get_by_code_review_id.return_value = [
        build_finding(start_line=4)
    ]

    result = await service._prepare_github_review(
        user_id=user_id,
        review=review,
    )

    assert result["owner"] == "octocat"
    assert result["repo"] == "Hello-World"
    assert result["pull_number"] == 12

    assert result["payload"]["commit_id"] == "a" * 40
    assert result["payload"]["event"] == "COMMENT"
    assert len(result["payload"]["comments"]) == 1

    service.diff_service.get_pull_request_diff.assert_awaited_once_with(
        user_id=user_id,
        pull_request_id=review.pull_request_id,
    )


@pytest.mark.anyio
async def test_prepare_github_review_rejects_changed_pull_request():
    service = build_service()
    user_id = uuid4()

    review = SimpleNamespace(
        id=uuid4(),
        pull_request_id=uuid4(),
        reviewed_head_sha="a" * 40,
        summary="Review completed.",
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="octocat/Hello-World"
            ),
        ),
    )

    service.diff_service.get_pull_request_diff.return_value = {
        "head_sha": "b" * 40,
        "files": [],
    }

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="changed since this review",
    ):
        await service._prepare_github_review(
            user_id=user_id,
            review=review,
        )

    service.finding_repository.get_by_code_review_id.assert_not_called()


@pytest.mark.anyio
async def test_prepare_github_review_rejects_invalid_repository():
    service = build_service()
    user_id = uuid4()

    review = SimpleNamespace(
        id=uuid4(),
        pull_request_id=uuid4(),
        reviewed_head_sha="a" * 40,
        summary="Review completed.",
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="invalid/repository/name"
            ),
        ),
    )

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="Invalid repository identity",
    ):
        await service._prepare_github_review(
            user_id=user_id,
            review=review,
        )

    service.diff_service.get_pull_request_diff.assert_not_awaited()

def test_get_owned_completed_review():
    service = build_service()

    user_id = uuid4()
    review_id = uuid4()

    connection = SimpleNamespace(id=uuid4())
    review = SimpleNamespace(
        id=review_id,
        status="completed",
        reviewed_head_sha="a" * 40,
    )

    service.connection_repository.get_by_user_id.return_value = connection
    service.review_repository.get_by_id_and_connection_id.return_value = review

    result_connection, result_review = service._get_owned_completed_review(
        user_id=user_id,
        review_id=review_id,
    )

    assert result_connection is connection
    assert result_review is review


def test_get_owned_completed_review_rejects_missing_connection():
    service = build_service()
    service.connection_repository.get_by_user_id.return_value = None

    with pytest.raises(GitHubReviewPublishingAccessError):
        service._get_owned_completed_review(
            user_id=uuid4(),
            review_id=uuid4(),
        )

    service.review_repository.get_by_id_and_connection_id.assert_not_called()


def test_get_owned_completed_review_rejects_unowned_review():
    service = build_service()
    service.connection_repository.get_by_user_id.return_value = (
        SimpleNamespace(id=uuid4())
    )
    service.review_repository.get_by_id_and_connection_id.return_value = None

    with pytest.raises(GitHubReviewPublishingAccessError):
        service._get_owned_completed_review(
            user_id=uuid4(),
            review_id=uuid4(),
        )


def test_get_owned_completed_review_rejects_incomplete_review():
    service = build_service()
    service.connection_repository.get_by_user_id.return_value = (
        SimpleNamespace(id=uuid4())
    )
    service.review_repository.get_by_id_and_connection_id.return_value = (
        SimpleNamespace(
            id=uuid4(),
            status="in_progress",
            reviewed_head_sha="a" * 40,
        )
    )

    with pytest.raises(GitHubReviewPublishingValidationError):
        service._get_owned_completed_review(
            user_id=uuid4(),
            review_id=uuid4(),
        )


@pytest.mark.parametrize(
    "reviewed_head_sha",
    [
        None,
        "",
        "a" * 39,
        "a" * 41,
        "g" * 40,
        123,
    ],
)
def test_get_owned_completed_review_rejects_invalid_sha(reviewed_head_sha):
    service = build_service()
    service.connection_repository.get_by_user_id.return_value = (
        SimpleNamespace(id=uuid4())
    )
    service.review_repository.get_by_id_and_connection_id.return_value = (
        SimpleNamespace(
            id=uuid4(),
            status="completed",
            reviewed_head_sha=reviewed_head_sha,
        )
    )

    with pytest.raises(GitHubReviewPublishingValidationError):
        service._get_owned_completed_review(
            user_id=uuid4(),
            review_id=uuid4(),
        )

@pytest.mark.anyio
async def test_get_verified_pull_request_diff():
    service = build_service()
    user_id = uuid4()

    review = SimpleNamespace(
        pull_request_id=uuid4(),
        reviewed_head_sha="a" * 40,
    )

    diff = {
        "head_sha": "a" * 40,
        "base_sha": "b" * 40,
        "files": [],
    }

    service.diff_service.get_pull_request_diff.return_value = diff

    result = await service._get_verified_pull_request_diff(
        user_id=user_id,
        review=review,
    )

    assert result == diff
    service.diff_service.get_pull_request_diff.assert_awaited_once_with(
        user_id=user_id,
        pull_request_id=review.pull_request_id,
    )


@pytest.mark.anyio
async def test_get_verified_pull_request_diff_rejects_changed_head():
    service = build_service()

    review = SimpleNamespace(
        pull_request_id=uuid4(),
        reviewed_head_sha="a" * 40,
    )

    service.diff_service.get_pull_request_diff.return_value = {
        "head_sha": "b" * 40,
        "base_sha": "c" * 40,
        "files": [],
    }

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="Pull request has changed since this review was generated",
    ):
        await service._get_verified_pull_request_diff(
            user_id=uuid4(),
            review=review,
        )

@pytest.mark.anyio
@pytest.mark.parametrize(
    "pull_number",
    [0, -1, True, "12", None],
)
async def test_prepare_github_review_rejects_invalid_pull_number(
    pull_number,
):
    service = build_service()

    review = SimpleNamespace(
        pull_request=SimpleNamespace(
            pr_number=pull_number,
            repository=SimpleNamespace(
                full_name="owner/repo",
            ),
        ),
    )

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="Invalid pull request number.",
    ):
        await service._prepare_github_review(
            user_id=uuid4(),
            review=review,
        )

    service.diff_service.get_pull_request_diff.assert_not_awaited()

@pytest.mark.anyio
async def test_prepare_github_review_builds_complete_payload():
    service = build_service()

    user_id = uuid4()

    review = SimpleNamespace(
        id=uuid4(),
        pull_request_id=uuid4(),
        reviewed_head_sha="a" * 40,
        summary="Found a potential issue.",
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="owner/repo",
            ),
        ),
    )

    diff = {
        "head_sha": "a" * 40,
        "base_sha": "b" * 40,
        "files": [
            {
                "filename": "app/main.py",
                "status": "modified",
                "additions": 2,
                "deletions": 0,
                "changes": 2,
                "patch": (
                    "@@ -3,0 +4,2 @@\n"
                    "+result = calculate()\n"
                    "+print(result)\n"
                ),
            }
        ],
    }

    service.diff_service.get_pull_request_diff.return_value = diff

    service.finding_repository.get_by_code_review_id.return_value = [
        build_finding(
            file_path="app/main.py",
            start_line=4,
        )
    ]

    result = await service._prepare_github_review(
        user_id=user_id,
        review=review,
    )

    assert result["owner"] == "owner"
    assert result["repo"] == "repo"
    assert result["pull_number"] == 12

    payload = result["payload"]

    assert payload["commit_id"] == "a" * 40
    assert payload["body"] == "Found a potential issue."
    assert payload["event"] == "COMMENT"
    assert len(payload["comments"]) == 1
    assert payload["comments"][0]["path"] == "app/main.py"
    assert payload["comments"][0]["line"] == 4
    assert payload["comments"][0]["side"] == "RIGHT"

@pytest.mark.anyio
@pytest.mark.parametrize(
    "diff",
    [
        None,
        [],
        {},
        {"head_sha": "invalid", "files": []},
        {"head_sha": "g" * 40, "files": []},
        {"head_sha": "a" * 40, "files": None},
    ],
)
async def test_get_verified_pull_request_diff_rejects_invalid_response(
    diff,
):
    service = build_service()

    review = SimpleNamespace(
        pull_request_id=uuid4(),
        reviewed_head_sha="a" * 40,
    )

    service.diff_service.get_pull_request_diff.return_value = diff

    with pytest.raises(GitHubReviewPublishingValidationError):
        await service._get_verified_pull_request_diff(
            user_id=uuid4(),
            review=review,
        )

def test_build_github_review_comments_rejects_invalid_finding():
    service = build_service()

    review = SimpleNamespace(
        id=uuid4(),
        summary="Potential issue found.",
    )

    invalid_finding = build_finding(
        file_path="app/main.py",
        start_line=-1,
    )

    service.finding_repository.get_by_code_review_id.return_value = [
        invalid_finding
    ]

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="Persisted review findings failed validation.",
    ):
        service._build_github_review_comments(
            review=review,
            diff=build_diff(),
        )

def test_build_github_review_payload_rejects_invalid_comment():
    service = build_service()

    review = SimpleNamespace(
        reviewed_head_sha="a" * 40,
        summary="Potential issue found.",
    )

    invalid_comment = SimpleNamespace(
        model_dump=lambda **kwargs: {
            "path": "app/main.py",
            "body": "Invalid comment",
            "line": -1,
            "side": "RIGHT",
        }
    )

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="GitHub review payload failed validation.",
    ):
        service._build_github_review_payload(
            review=review,
            comments=[invalid_comment],
        )

def test_calculate_request_hash_is_deterministic():
    from app.schemas.github_review import GitHubReviewRequest

    payload = GitHubReviewRequest(
        commit_id="a" * 40,
        body="Review summary",
        event="COMMENT",
        comments=[],
    )

    first_hash = (
        GitHubReviewPublishingService._calculate_request_hash(payload)
    )
    second_hash = (
        GitHubReviewPublishingService._calculate_request_hash(payload)
    )

    assert first_hash == second_hash
    assert len(first_hash) == 64


def test_calculate_request_hash_changes_with_payload():
    from app.schemas.github_review import GitHubReviewRequest

    first_payload = GitHubReviewRequest(
        commit_id="a" * 40,
        body="Review summary",
        event="COMMENT",
        comments=[],
    )

    second_payload = GitHubReviewRequest(
        commit_id="a" * 40,
        body="Different summary",
        event="COMMENT",
        comments=[],
    )

    first_hash = (
        GitHubReviewPublishingService._calculate_request_hash(first_payload)
    )
    second_hash = (
        GitHubReviewPublishingService._calculate_request_hash(second_payload)
    )

    assert first_hash != second_hash

@pytest.mark.parametrize(
    "status",
    ["submitted", "publishing", "unknown", "failed", "invalid"],
)
def test_validate_publication_state_rejects_non_pending(status):
    publication = MagicMock()
    publication.status = status

    with pytest.raises(GitHubReviewPublishingValidationError):
        GitHubReviewPublishingService._validate_publication_state(
            publication
        )


def test_validate_publication_state_accepts_pending():
    publication = MagicMock()
    publication.status = "pending"

    GitHubReviewPublishingService._validate_publication_state(
        publication
    )

def test_reserve_publication_creates_new_record():
    service = build_service()
    code_review_id = uuid4()

    publication = MagicMock()
    publication.status = "pending"
    publication.request_hash = "b" * 64
    publication.reviewed_head_sha = "a" * 40

    service.publication_repository.get_by_code_review_id.return_value = None
    service.publication_repository.create.return_value = publication

    result = service._reserve_publication(
        code_review_id=code_review_id,
        reviewed_head_sha="a" * 40,
        request_hash="b" * 64,
    )

    assert result is publication
    service.publication_repository.create.assert_called_once()
    service.db.flush.assert_called_once()


def test_reserve_publication_reuses_matching_pending_record():
    service = build_service()

    publication = MagicMock()
    publication.status = "pending"
    publication.request_hash = "b" * 64
    publication.reviewed_head_sha = "a" * 40

    service.publication_repository.get_by_code_review_id.return_value = publication

    result = service._reserve_publication(
        code_review_id=uuid4(),
        reviewed_head_sha="a" * 40,
        request_hash="b" * 64,
    )

    assert result is publication
    service.publication_repository.create.assert_not_called()


def test_reserve_publication_rejects_different_payload():
    service = build_service()

    publication = MagicMock()
    publication.status = "pending"
    publication.request_hash = "c" * 64
    publication.reviewed_head_sha = "a" * 40

    service.publication_repository.get_by_code_review_id.return_value = publication

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="payload differs",
    ):
        service._reserve_publication(
            code_review_id=uuid4(),
            reviewed_head_sha="a" * 40,
            request_hash="b" * 64,
        )

    service.publication_repository.create.assert_not_called()


def test_reserve_publication_rolls_back_integrity_error():
    service = build_service()

    service.publication_repository.get_by_code_review_id.return_value = None
    service.publication_repository.create.side_effect = IntegrityError(
        "INSERT",
        {},
        Exception("duplicate"),
    )

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="reservation already exists",
    ):
        service._reserve_publication(
            code_review_id=uuid4(),
            reviewed_head_sha="a" * 40,
            request_hash="b" * 64,
        )

    service.db.rollback.assert_called_once()

def test_claim_publication_commits_successful_claim():
    service = build_service()

    publication = MagicMock()
    publication.id = uuid4()

    service.publication_repository.claim_for_publishing.return_value = True

    service._claim_publication(publication)

    service.publication_repository.claim_for_publishing.assert_called_once()
    service.db.commit.assert_called_once()
    service.db.rollback.assert_not_called()


def test_claim_publication_rolls_back_when_claim_fails():
    service = build_service()

    publication = MagicMock()
    publication.id = uuid4()

    service.publication_repository.claim_for_publishing.return_value = False

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="already claimed",
    ):
        service._claim_publication(publication)

    service.db.rollback.assert_called_once()
    service.db.commit.assert_not_called()

def test_mark_publication_submitted():
    service = build_service()

    publication = MagicMock()
    github_response = {
        "id": 123456,
        "html_url": "https://github.com/example/repo/pull/12#pullrequestreview-123456",
        "state": "COMMENTED",
    }

    service._mark_publication_submitted(
        publication,
        github_response,
    )

    service.publication_repository.update.assert_called_once()

    update_kwargs = (
        service.publication_repository.update.call_args.kwargs
    )

    assert update_kwargs["status"] == "submitted"
    assert update_kwargs["github_review_id"] == 123456
    assert update_kwargs["html_url"] == github_response["html_url"]
    assert update_kwargs["completed_at"] is not None

    service.db.commit.assert_called_once()

def test_mark_publication_failed():
    service = build_service()
    publication = MagicMock()

    service._mark_publication_failed(publication)

    service.publication_repository.update.assert_called_once()

    update_kwargs = service.publication_repository.update.call_args.kwargs

    assert update_kwargs["status"] == "failed"
    assert update_kwargs["completed_at"] is not None
    service.db.commit.assert_called_once()


def test_mark_publication_unknown():
    service = build_service()
    publication = MagicMock()

    service._mark_publication_unknown(publication)

    service.publication_repository.update.assert_called_once()

    update_kwargs = service.publication_repository.update.call_args.kwargs

    assert update_kwargs["status"] == "unknown"
    assert update_kwargs["completed_at"] is not None
    service.db.commit.assert_called_once()


@pytest.mark.anyio
async def test_publish_review_successfully(monkeypatch):
    service = build_service()

    user_id = uuid4()
    review_id = uuid4()
    publication_id = uuid4()

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )

    review = SimpleNamespace(
        id=review_id,
        reviewed_head_sha="a" * 40,
    )

    publication = SimpleNamespace(id=publication_id)

    prepared = {
        "owner": "example",
        "repo": "repo",
        "pull_number": 12,
        "payload": {
            "commit_id": "a" * 40,
            "body": "Review completed successfully.",
            "event": "COMMENT",
            "comments": [],
        },
    }

    github_response = {
        "id": 123456,
        "html_url": (
            "https://github.com/example/repo/pull/12"
            "#pullrequestreview-123456"
        ),
        "state": "COMMENTED",
    }

    service._get_owned_completed_review = MagicMock(
        return_value=(connection, review)
    )

    service._prepare_github_review = AsyncMock(
        return_value=prepared
    )

    service._reserve_publication = MagicMock(
        return_value=publication
    )

    service._claim_publication = MagicMock()

    service._mark_publication_submitted = MagicMock()

    service.github_service.create_pull_request_review = AsyncMock(
        return_value=github_response
    )

    monkeypatch.setattr(
        "app.services.github_review_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    result = await service.publish_review(
        user_id=user_id,
        review_id=review_id,
    )

    assert result == {
        "publication_id": str(publication_id),
        "status": "submitted",
        "github_review_id": 123456,
        "html_url": github_response["html_url"],
    }

    service._get_owned_completed_review.assert_called_once_with(
        user_id=user_id,
        review_id=review_id,
    )

    service._prepare_github_review.assert_awaited_once()

    service._reserve_publication.assert_called_once()

    service._claim_publication.assert_called_once_with(publication)

    service.github_service.create_pull_request_review.assert_awaited_once()

    service._mark_publication_submitted.assert_called_once_with(
        publication=publication,
        github_response=github_response,
    )


@pytest.mark.anyio
async def test_publish_review_marks_definitive_github_rejection_failed(
    monkeypatch,
):
    service = build_service()

    user_id = uuid4()
    review_id = uuid4()
    publication = SimpleNamespace(id=uuid4())

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )

    review = SimpleNamespace(
        id=review_id,
        reviewed_head_sha="a" * 40,
    )

    prepared = {
        "owner": "example",
        "repo": "repo",
        "pull_number": 12,
        "payload": {
            "commit_id": "a" * 40,
            "body": "Review completed successfully.",
            "event": "COMMENT",
            "comments": [],
        },
    }

    service._get_owned_completed_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_github_review = AsyncMock(
        return_value=prepared
    )
    service._reserve_publication = MagicMock(
        return_value=publication
    )
    service._claim_publication = MagicMock()
    service._mark_publication_failed = MagicMock()
    service._mark_publication_unknown = MagicMock()

    request = httpx.Request(
        "POST",
        "https://api.github.com/repos/example/repo/pulls/12/reviews",
    )
    response = httpx.Response(
        403,
        request=request,
    )

    service.github_service.create_pull_request_review = AsyncMock(
        side_effect=httpx.HTTPStatusError(
            "Forbidden",
            request=request,
            response=response,
        )
    )

    monkeypatch.setattr(
        "app.services.github_review_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="HTTP 403",
    ):
        await service.publish_review(
            user_id=user_id,
            review_id=review_id,
        )

    service._mark_publication_failed.assert_called_once_with(
        publication
    )
    service._mark_publication_unknown.assert_not_called()


@pytest.mark.anyio
async def test_publish_review_marks_timeout_as_unknown(monkeypatch):
    service = build_service()

    user_id = uuid4()
    review_id = uuid4()
    publication = SimpleNamespace(id=uuid4())

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )

    review = SimpleNamespace(
        id=review_id,
        reviewed_head_sha="a" * 40,
    )

    prepared = {
        "owner": "example",
        "repo": "repo",
        "pull_number": 12,
        "payload": {
            "commit_id": "a" * 40,
            "body": "Review completed successfully.",
            "event": "COMMENT",
            "comments": [],
        },
    }

    service._get_owned_completed_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_github_review = AsyncMock(
        return_value=prepared
    )
    service._reserve_publication = MagicMock(
        return_value=publication
    )
    service._claim_publication = MagicMock()
    service._mark_publication_failed = MagicMock()
    service._mark_publication_unknown = MagicMock()

    service.github_service.create_pull_request_review = AsyncMock(
        side_effect=httpx.TimeoutException(
            "GitHub request timed out."
        )
    )

    monkeypatch.setattr(
        "app.services.github_review_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    with pytest.raises(
        GitHubReviewPublishingServiceError,
        match="outcome is unknown",
    ):
        await service.publish_review(
            user_id=user_id,
            review_id=review_id,
        )

    service._mark_publication_unknown.assert_called_once_with(
        publication
    )
    service._mark_publication_failed.assert_not_called()


@pytest.mark.anyio
async def test_publish_review_marks_github_server_error_as_unknown(
    monkeypatch,
):
    service = build_service()

    user_id = uuid4()
    review_id = uuid4()
    publication = SimpleNamespace(id=uuid4())

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )
    review = SimpleNamespace(
        id=review_id,
        reviewed_head_sha="a" * 40,
    )

    prepared = {
        "owner": "example",
        "repo": "repo",
        "pull_number": 12,
        "payload": {
            "commit_id": "a" * 40,
            "body": "Review completed successfully.",
            "event": "COMMENT",
            "comments": [],
        },
    }

    service._get_owned_completed_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_github_review = AsyncMock(
        return_value=prepared
    )
    service._reserve_publication = MagicMock(
        return_value=publication
    )
    service._claim_publication = MagicMock()
    service._mark_publication_failed = MagicMock()
    service._mark_publication_unknown = MagicMock()

    request = httpx.Request(
        "POST",
        "https://api.github.com/repos/example/repo/pulls/12/reviews",
    )
    response = httpx.Response(500, request=request)

    service.github_service.create_pull_request_review = AsyncMock(
        side_effect=httpx.HTTPStatusError(
            "Internal Server Error",
            request=request,
            response=response,
        )
    )

    monkeypatch.setattr(
        "app.services.github_review_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    with pytest.raises(
        GitHubReviewPublishingServiceError,
        match="response was uncertain",
    ):
        await service.publish_review(user_id, review_id)

    service._mark_publication_unknown.assert_called_once_with(
        publication
    )
    service._mark_publication_failed.assert_not_called()


@pytest.mark.anyio
async def test_publish_review_prevents_duplicate_submission(
    monkeypatch,
):
    service = build_service()

    user_id = uuid4()
    review_id = uuid4()

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )
    review = SimpleNamespace(
        id=review_id,
        reviewed_head_sha="a" * 40,
    )

    service._get_owned_completed_review = MagicMock(
        return_value=(connection, review)
    )

    service._prepare_github_review = AsyncMock(
        return_value={
            "owner": "example",
            "repo": "repo",
            "pull_number": 12,
            "payload": {
                "commit_id": "a" * 40,
                "body": "Review completed successfully.",
                "event": "COMMENT",
                "comments": [],
            },
        }
    )

    service._reserve_publication = MagicMock(
        side_effect=GitHubReviewPublishingValidationError(
            "This code review has already been published."
        )
    )

    service.github_service.create_pull_request_review = AsyncMock()

    monkeypatch.setattr(
        "app.services.github_review_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    service._claim_publication = MagicMock()

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="already been published",
    ):
        await service.publish_review(user_id, review_id)

    service._claim_publication.assert_not_called()
    service.github_service.create_pull_request_review.assert_not_called()


@pytest.mark.anyio
async def test_publish_review_stops_when_token_decryption_fails(
    monkeypatch,
):
    service = build_service()

    user_id = uuid4()
    review_id = uuid4()

    connection = SimpleNamespace(
        encrypted_access_token="invalid-encrypted-token"
    )
    review = SimpleNamespace(
        id=review_id,
        reviewed_head_sha="a" * 40,
    )

    service._get_owned_completed_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_github_review = AsyncMock(
        return_value={
            "owner": "example",
            "repo": "repo",
            "pull_number": 12,
            "payload": {
                "commit_id": "a" * 40,
                "body": "Review completed successfully.",
                "event": "COMMENT",
                "comments": [],
            },
        }
    )

    service._reserve_publication = MagicMock()
    service._claim_publication = MagicMock()
    service.github_service.create_pull_request_review = AsyncMock()

    def fail_decryption(token):
        raise ValueError("Unable to decrypt GitHub access token.")

    monkeypatch.setattr(
        "app.services.github_review_publishing_service.decrypt_github_token",
        fail_decryption,
    )

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="Unable to access the GitHub connection securely",
    ):
        await service.publish_review(user_id, review_id)

    service._reserve_publication.assert_not_called()
    service._claim_publication.assert_not_called()
    service.github_service.create_pull_request_review.assert_not_called()


def test_mark_publication_submitted_propagates_database_commit_failure():
    from sqlalchemy.exc import SQLAlchemyError

    service = build_service()
    publication = MagicMock()

    github_response = {
        "id": 123456,
        "html_url": "https://github.com/example/repo/pull/12",
        "state": "COMMENTED",
    }

    service.db.commit.side_effect = SQLAlchemyError(
        "Database commit failed."
    )

    with pytest.raises(
        SQLAlchemyError,
        match="Database commit failed",
    ):
        service._mark_publication_submitted(
            publication,
            github_response,
        )

    service.publication_repository.update.assert_called_once()

    update_kwargs = (
        service.publication_repository.update.call_args.kwargs
    )

    assert update_kwargs["status"] == "submitted"
    assert update_kwargs["github_review_id"] == 123456

    service.db.commit.assert_called_once()


@pytest.mark.anyio
async def test_publish_review_does_not_retry_after_database_commit_failure(
    monkeypatch,
):
    from sqlalchemy.exc import SQLAlchemyError

    service = build_service()

    user_id = uuid4()
    review_id = uuid4()
    publication = SimpleNamespace(id=uuid4())

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )
    review = SimpleNamespace(
        id=review_id,
        reviewed_head_sha="a" * 40,
    )

    prepared = {
        "owner": "example",
        "repo": "repo",
        "pull_number": 12,
        "payload": {
            "commit_id": "a" * 40,
            "body": "Review completed successfully.",
            "event": "COMMENT",
            "comments": [],
        },
    }

    github_response = {
        "id": 123456,
        "html_url": "https://github.com/example/repo/pull/12",
        "state": "COMMENTED",
    }

    service._get_owned_completed_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_github_review = AsyncMock(
        return_value=prepared
    )
    service._reserve_publication = MagicMock(
        return_value=publication
    )
    service._claim_publication = MagicMock()

    service.github_service.create_pull_request_review = AsyncMock(
        return_value=github_response
    )

    monkeypatch.setattr(
        "app.services.github_review_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    service.db.commit.side_effect = SQLAlchemyError(
        "Database commit failed."
    )

    with pytest.raises(
        SQLAlchemyError,
        match="Database commit failed",
    ):
        await service.publish_review(
            user_id=user_id,
            review_id=review_id,
        )

    service.github_service.create_pull_request_review.assert_awaited_once()

    service.publication_repository.update.assert_called_once()

    update_kwargs = (
        service.publication_repository.update.call_args.kwargs
    )
    assert update_kwargs["status"] == "submitted"
    assert update_kwargs["github_review_id"] == 123456

    service.db.commit.assert_called_once()


def test_publishing_state_requires_manual_reconciliation():
    service = build_service()

    publication = SimpleNamespace(
        status="publishing",
    )

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="Manual reconciliation is required"
    ):
        service._validate_publication_state(publication)
