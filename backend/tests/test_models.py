
import uuid

from app.models import User, GitHubInstallation, Repository, PullRequest


def test_user_model():
    user = User(
        github_user_id=123456,
        github_username="testuser",
    )

    assert isinstance(user.id, uuid.UUID)
    assert user.github_user_id == 123456
    assert user.github_username == "testuser"


def test_github_installation_model():
    installation = GitHubInstallation(
        github_installation_id=987654,
        account_login="test-org",
        account_type="Organization",
        installed_by_user_id=uuid.uuid4(),
    )

    assert isinstance(installation.id, uuid.UUID)
    assert installation.github_installation_id == 987654
    assert installation.account_login == "test-org"

def test_repository_model():
    repository = Repository(
        github_repo_id=555123,
        full_name="Nofail-12/CodeGuardian-AI",
        installation_id=uuid.uuid4(),
    )

    assert isinstance(repository.id, uuid.UUID)
    assert repository.github_repo_id == 555123
    assert repository.full_name == "Nofail-12/CodeGuardian-AI"
    assert repository.default_branch is None

def test_pull_request_model():
    pull_request = PullRequest(
        github_pr_id=789123,
        pr_number=15,
        title="Add AI code review functionality",
        head_sha="a" * 40,
        base_sha="b" * 40,
        repository_id=uuid.uuid4(),
    )

    assert isinstance(pull_request.id, uuid.UUID)
    assert pull_request.github_pr_id == 789123
    assert pull_request.pr_number == 15
    assert pull_request.title == "Add AI code review functionality"
    assert pull_request.state == "open"
    assert pull_request.repository_id is not None
