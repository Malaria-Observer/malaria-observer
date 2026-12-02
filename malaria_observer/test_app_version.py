"""Tests for scripts/app-version.sh, run against throwaway Git repositories."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "app-version.sh"

# Keep the repositories independent of whatever Git configuration the machine
# running the tests has (signing, default branch, hooks), and give commits an
# identity without writing any Git config.
GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        env=GIT_ENV,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def commit(repo: Path, message: str = "commit") -> str:
    git(repo, "commit", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def app_version(repo: Path) -> str:
    result = subprocess.run(
        ["sh", str(SCRIPT)],
        cwd=repo,
        env=GIT_ENV,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "--quiet", "--initial-branch=main")
    return tmp_path


def test_on_a_tag_shows_the_tag_and_commit(repo: Path) -> None:
    sha = commit(repo)
    git(repo, "tag", "v1.4.0")

    assert app_version(repo) == f"v1.4.0/{sha[:7]}"


def test_commits_after_a_tag_show_the_count(repo: Path) -> None:
    commit(repo)
    git(repo, "tag", "v1.4.0")
    commit(repo)
    sha = commit(repo)

    assert app_version(repo) == f"v1.4.0+2/{sha[:7]}"


def test_latest_matching_tag_is_used(repo: Path) -> None:
    commit(repo)
    git(repo, "tag", "v1.3.0")
    commit(repo)
    git(repo, "tag", "v1.4.0")
    sha = commit(repo)

    assert app_version(repo) == f"v1.4.0+1/{sha[:7]}"


def test_tags_that_do_not_match_the_version_pattern_are_ignored(repo: Path) -> None:
    commit(repo)
    git(repo, "tag", "v1.4.0")
    commit(repo)
    # Nearer to HEAD than v1.4.0, but not v*.*.*.
    git(repo, "tag", "nightly")
    git(repo, "tag", "v1.5")
    sha = commit(repo)

    assert app_version(repo) == f"v1.4.0+2/{sha[:7]}"


def test_only_non_matching_tags_gives_the_commit_alone(repo: Path) -> None:
    commit(repo)
    git(repo, "tag", "nightly")
    git(repo, "tag", "v1.5")
    sha = commit(repo)

    assert app_version(repo) == sha[:7]


def test_no_tags_gives_the_commit_alone(repo: Path) -> None:
    sha = commit(repo)

    assert app_version(repo) == sha[:7]


def test_commit_is_always_seven_characters(repo: Path) -> None:
    commit(repo)
    git(repo, "tag", "v2.0.0")

    version = app_version(repo)

    assert len(version.rsplit("/", 1)[1]) == 7
