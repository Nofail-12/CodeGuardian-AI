
import uuid

from app.models import User, GitHubInstallation, Repository, PullRequest, CodeReview, ReviewFinding, GeneratedTest, TestRun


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

def test_code_review_model():
    review = CodeReview(
        pull_request_id=uuid.uuid4(),
        summary="Potential performance improvements identified.",
        model_name="gpt-model",
    )

    assert isinstance(review.id, uuid.UUID)
    assert review.status == "pending"
    assert review.summary == "Potential performance improvements identified."
    assert review.model_name == "gpt-model"
    assert review.pull_request_id is not None

def test_review_finding_model():
    finding = ReviewFinding(
        code_review_id=uuid.uuid4(),
        category="security",
        severity="high",
        title="Potential SQL injection",
        description="User input is not properly parameterized.",
        file_path="app/database.py",
        start_line=25,
        end_line=28,
    )

    assert isinstance(finding.id, uuid.UUID)
    assert finding.category == "security"
    assert finding.severity == "high"
    assert finding.title == "Potential SQL injection"
    assert finding.file_path == "app/database.py"
    assert finding.start_line == 25
    assert finding.end_line == 28

def test_generated_test_model():
    generated_test = GeneratedTest(
        code_review_id=uuid.uuid4(),
        file_path="tests/test_auth.py",
        test_code="def test_login():\n    assert True",
    )

    assert isinstance(generated_test.id, uuid.UUID)
    assert generated_test.status == "generated"
    assert generated_test.file_path == "tests/test_auth.py"
    assert "def test_login()" in generated_test.test_code
    assert generated_test.code_review_id is not None

def test_test_run_model():
    test_run = TestRun(
        code_review_id=uuid.uuid4(),
        exit_code=0,
        execution_summary="All generated tests passed successfully.",
    )

    assert isinstance(test_run.id, uuid.UUID)
    assert test_run.status == "pending"
    assert test_run.exit_code == 0
    assert test_run.execution_summary == (
        "All generated tests passed successfully."
    )
    assert test_run.code_review_id is not None
