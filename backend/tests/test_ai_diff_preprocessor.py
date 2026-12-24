
import pytest

from app.services.ai_diff_preprocessor import AIDiffPreprocessor


def create_file(
    filename="app/main.py",
    patch="@@ -1,2 +1,3 @@\n+return True",
    **overrides,
):
    file_data = {
        "filename": filename,
        "status": "modified",
        "additions": 1,
        "deletions": 0,
        "changes": 1,
        "patch": patch,
    }

    file_data.update(overrides)

    return file_data


def test_preprocess_returns_valid_files():
    result = AIDiffPreprocessor.preprocess(
        [create_file()]
    )

    assert result.total_files == 1
    assert result.skipped_count == 0
    assert result.files[0]["filename"] == "app/main.py"


def test_preprocess_preserves_patch_content():
    patch = "@@ -1,2 +1,3 @@\n+return True"

    result = AIDiffPreprocessor.preprocess(
        [create_file(patch=patch)]
    )

    assert result.files[0]["patch"] == patch


def test_preprocess_skips_missing_patch():
    result = AIDiffPreprocessor.preprocess(
        [create_file(patch=None)]
    )

    assert result.total_files == 0
    assert result.skipped_count == 1
    assert result.skipped_files[0]["reason"] == (
        "No text patch available."
    )


def test_preprocess_skips_empty_patch():
    result = AIDiffPreprocessor.preprocess(
        [create_file(patch="   ")]
    )

    assert result.total_files == 0
    assert result.skipped_count == 1


def test_preprocess_skips_patch_exceeding_file_limit():
    patch = "x" * (AIDiffPreprocessor.MAX_PATCH_SIZE + 1)

    result = AIDiffPreprocessor.preprocess(
        [create_file(patch=patch)]
    )

    assert result.total_files == 0
    assert result.skipped_count == 1
    assert "per-file size limit" in (
        result.skipped_files[0]["reason"]
    )


def test_preprocess_enforces_total_patch_limit():
    patch = "x" * 10_000

    files = [
        create_file(
            filename=f"app/file_{index}.py",
            patch=patch,
        )
        for index in range(7)
    ]

    result = AIDiffPreprocessor.preprocess(files)

    assert result.total_files == 6
    assert result.skipped_count == 1
    assert "total size limit" in (
        result.skipped_files[0]["reason"]
    )


def test_preprocess_rejects_too_many_files():
    files = [
        create_file(filename=f"app/file_{index}.py")
        for index in range(AIDiffPreprocessor.MAX_FILES + 1)
    ]

    with pytest.raises(
        ValueError,
        match="maximum of 40 changed files",
    ):
        AIDiffPreprocessor.preprocess(files)


@pytest.mark.parametrize(
    "overrides",
    [
        {"filename": ""},
        {"status": "invalid"},
        {"additions": -1},
        {"deletions": -1},
        {"changes": -1},
        {"additions": True},
        {"deletions": "1"},
        {"changes": None},
        {"status": []},
        {"status": {}},
    ],
)
def test_preprocess_rejects_invalid_metadata(overrides):
    with pytest.raises(
        ValueError,
        match="invalid file metadata",
    ):
        AIDiffPreprocessor.preprocess(
            [create_file(**overrides)]
        )


def test_preprocess_rejects_non_list_input():
    with pytest.raises(
        ValueError,
        match="Changed files must be a list",
    ):
        AIDiffPreprocessor.preprocess(None)


def test_preprocess_rejects_non_dictionary_file():
    with pytest.raises(
        ValueError,
        match="invalid file data",
    ):
        AIDiffPreprocessor.preprocess(["invalid"])


def test_preprocess_redacts_secrets_from_ai_patch():
    original_patch = (
        "@@ -1,2 +1,3 @@\n"
        '+password = "my-secret-password"'
    )

    result = AIDiffPreprocessor.preprocess(
        [create_file(patch=original_patch)]
    )

    processed_file = result.files[0]

    assert "my-secret-password" not in processed_file["patch"]
    assert "[REDACTED]" in processed_file["patch"]
    assert processed_file["secrets_detected"] == 1


def test_preprocess_preserves_original_patch():
    original_patch = (
        '@@ -1,2 +1,3 @@\n+api_key = "private-secret-123"'
    )

    result = AIDiffPreprocessor.preprocess(
        [create_file(patch=original_patch)]
    )

    processed_file = result.files[0]

    assert processed_file["original_patch"] == original_patch
    assert "private-secret-123" not in processed_file["patch"]


def test_preprocess_reports_total_secrets_detected():
    files = [
        create_file(
            filename="app/auth.py",
            patch='@@ -1 +1 @@\n+password = "secret-one"',
        ),
        create_file(
            filename="app/config.py",
            patch='@@ -1 +1 @@\n+api_key = "secret-two"',
        ),
    ]

    result = AIDiffPreprocessor.preprocess(files)

    assert result.total_secrets_detected == 2


def test_preprocess_preserves_patch_without_secrets():
    patch = (
        "@@ -1,2 +1,3 @@\n"
        "+def calculate_total(price, tax):\n"
        "+    return price + tax"
    )

    result = AIDiffPreprocessor.preprocess(
        [create_file(patch=patch)]
    )

    processed_file = result.files[0]

    assert processed_file["patch"] == patch
    assert processed_file["original_patch"] == patch
    assert processed_file["secrets_detected"] == 0
