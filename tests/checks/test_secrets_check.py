"""Each secret-shaped value here is joined from pieces when the tests run, so that this file holds
none: the secrets check examines it too."""

import os
import re
import subprocess

import pytest

from sds.checks import secrets_check
from sds.checks.assigned_secrets import KIND as ASSIGNED
from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.checks.secret_shapes import SECRET_SHAPES
from sds.checks.secrets_check import check_secrets

# One value of each shape in the list, in the list's order, with its kind.
VALUES = [
    ("private key", "-----BEGIN " + "RSA PRIVATE" + " KEY-----"),
    ("AWS access key", "AK" + "IA" + "ABCDEFGHIJKLMNOP"),
    ("GitHub token", "gh" + "p_" + "a1" * 18),
    ("GitHub token", "github" + "_pat_" + "a1" * 11),
    ("Slack token", "xo" + "xb-" + "1234567890ab"),
    ("OpenAI or Anthropic API key", " s" + "k-" + "a1" * 12),
    ("BWS access token", "0" + "." + "12345678-1234-1234-1234-123456789abc" + "." + "a1" * 12),
    ("SDS landlord credential", "sds" + "l_" + "a1" * 21 + "Q"),
]
IDS = ["private key", "AWS", "GitHub", "GitHub fine-grained", "Slack", "API key", "BWS", "landlord"]


def git(repository, *arguments):
    environment = {n: v for n, v in os.environ.items() if not n.startswith("GIT_")}
    names = ["-c", "user.name=A", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false"]
    done = subprocess.run(
        ["git", *names, *arguments], cwd=repository, env=environment, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def commit(repository, message="A change."):
    git(repository, "add", "--all")
    git(repository, "commit", "--quiet", "--allow-empty", "-m", message)
    return git(repository, "rev-parse", "HEAD")


@pytest.fixture
def tree(tmp_path):
    repository = tmp_path / "tree"
    repository.mkdir()
    git(repository, "init", "--quiet")
    (repository / "README.md").write_text("Nothing to see.\n")
    commit(repository)
    return repository


def result(tree):
    return run_check("secrets", lambda: check_secrets(tree))


def assert_failed_without_the_value(tree, value, *findings):
    checked = result(tree)
    assert checked.answer is Answer.FAILED
    for finding in findings:
        assert finding in checked.reason
    assert value.strip() not in str(checked)


def test_the_values_are_one_of_each_shape():
    assert [kind for kind, _ in VALUES] == [kind for kind, _ in SECRET_SHAPES]
    for (_, value), (_, pattern) in zip(VALUES, SECRET_SHAPES, strict=True):
        assert pattern.search(value)


def test_a_clean_tree_is_passed(tree):
    checked = result(tree)
    assert checked.answer is Answer.PASSED
    assert checked.examined == "1 files, and 1 versions of files and 1 commits"


@pytest.mark.parametrize(("kind", "value"), VALUES, ids=IDS)
def test_a_shape_in_a_tracked_file_is_failed_and_named(tree, kind, value):
    (tree / "part.txt").write_text(f"x = {value}\n")
    git(tree, "add", "part.txt")
    assert_failed_without_the_value(tree, value, f"part.txt holds a secret's shape: {kind}")


@pytest.mark.parametrize(("kind", "value"), VALUES, ids=IDS)
def test_a_shape_in_the_history_is_failed_and_names_the_commit(tree, kind, value):
    (tree / "part.txt").write_text(f"x = {value}\n")
    added = commit(tree)
    (tree / "part.txt").write_text("x = 1\n")
    commit(tree)
    finding = f"part.txt in commit {added[:12]} holds a secret's shape: {kind}"
    assert_failed_without_the_value(tree, value, finding)
    assert "part.txt holds" not in result(tree).reason


def test_a_shape_in_a_commit_message_is_failed(tree):
    kind, value = VALUES[2]
    added = commit(tree, f"Add {value}.")
    finding = f"the message of commit {added[:12]} holds a secret's shape: {kind}"
    assert_failed_without_the_value(tree, value, finding)


def test_a_new_file_that_git_would_track_is_examined(tree):
    kind, value = VALUES[1]
    (tree / "new.txt").write_text(value)
    assert_failed_without_the_value(tree, value, f"new.txt holds a secret's shape: {kind}")


def test_an_ignored_file_isnt_examined(tree):
    (tree / ".gitignore").write_text(".env\n")
    (tree / ".env").write_text(VALUES[1][1])
    assert result(tree).answer is Answer.PASSED


def test_a_file_that_isnt_utf8_is_still_searched(tree):
    kind, value = VALUES[0]
    (tree / "part.bin").write_bytes(b"\xff\x00" + value.encode() + b"\xfe")
    assert_failed_without_the_value(tree, value, f"part.bin holds a secret's shape: {kind}")


def test_a_deleted_tracked_file_is_left_to_the_history(tree):
    (tree / "notes.md").write_text("More.\n")
    commit(tree)
    (tree / "README.md").unlink()
    checked = result(tree)
    assert checked.answer is Answer.PASSED
    assert checked.examined == "1 files, and 2 versions of files and 2 commits"


def test_the_slug_the_lookbehind_exists_for_isnt_flagged(tree):
    slug = "task-the-reviewers-with-everything-they-need"
    assert re.search(r"sk-[A-Za-z0-9_-]{20,}", slug)
    (tree / "notes.md").write_text(f"{slug}\n")
    commit(tree, slug)
    assert result(tree).answer is Answer.PASSED


def test_a_tree_that_isnt_a_repository_is_couldnt_check(tmp_path):
    (tmp_path / "README.md").write_text("Nothing to see.\n")
    checked = result(tmp_path)
    assert checked.answer is Answer.COULDNT_CHECK
    assert "the files and the history weren't examined" in checked.reason


def test_a_tree_inside_another_repository_is_couldnt_check(tree):
    inner = tree / "inner"
    inner.mkdir()
    (inner / "README.md").write_text("Nothing to see.\n")
    checked = result(inner)
    assert checked.answer is Answer.COULDNT_CHECK
    assert "isn't the top of a git repository" in checked.reason


def test_a_callers_git_variables_dont_choose_the_repository(tree, tmp_path, monkeypatch):
    kind, value = VALUES[1]
    (tree / "part.txt").write_text(value)
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))
    assert_failed_without_the_value(tree, value, f"part.txt holds a secret's shape: {kind}")


def test_a_shallow_history_is_couldnt_check(tree, tmp_path):
    commit(tree)
    shallow = tmp_path / "shallow"
    git(tmp_path, "clone", "--quiet", "--depth", "1", f"file://{tree}", str(shallow))
    checked = result(shallow)
    assert checked.answer is Answer.COULDNT_CHECK
    assert "the history is shallow" in checked.reason


def test_a_repository_with_no_commits_is_couldnt_check_and_still_examines_its_files(tmp_path):
    git(tmp_path, "init", "--quiet")
    (tmp_path / "README.md").write_text("Nothing to see.\n")
    checked = result(tmp_path)
    assert checked.answer is Answer.COULDNT_CHECK
    assert "the history wasn't examined" in checked.reason
    kind, value = VALUES[1]
    (tmp_path / "part.txt").write_text(value)
    assert_failed_without_the_value(tmp_path, value, f"part.txt holds a secret's shape: {kind}")


def test_a_tracked_file_that_cant_be_read_is_couldnt_check_and_named(tree):
    path = tree / "README.md"
    path.chmod(0)
    try:
        checked = result(tree)
    finally:
        path.chmod(0o644)
    assert checked.answer is Answer.COULDNT_CHECK
    assert "README.md wasn't examined" in checked.reason


def test_a_directory_git_cant_open_is_couldnt_check_and_named(tree):
    closed = tree / "closed"
    closed.mkdir()
    (closed / "part.txt").write_text("x = 1\n")
    closed.chmod(0)
    try:
        checked = result(tree)
    finally:
        closed.chmod(0o755)
    assert checked.answer is Answer.COULDNT_CHECK
    assert "git couldn't list every file" in checked.reason
    assert "closed" in checked.reason


@pytest.mark.parametrize("cleaned", ["x = 1\n", None], ids=["rewritten", "deleted"])
def test_a_shape_staged_and_then_cleaned_in_the_tree_is_failed(tree, cleaned):
    kind, value = VALUES[2]
    (tree / "part.txt").write_text(value)
    git(tree, "add", "part.txt")
    if cleaned is None:
        (tree / "part.txt").unlink()
    else:
        (tree / "part.txt").write_text(cleaned)
    finding = f"part.txt, as staged, holds a secret's shape: {kind}"
    assert_failed_without_the_value(tree, value, finding)


def test_a_staged_file_the_same_as_the_tree_is_named_once(tree):
    kind, value = VALUES[2]
    (tree / "part.txt").write_text(value)
    git(tree, "add", "part.txt")
    assert result(tree).reason == f"part.txt holds a secret's shape: {kind}"


def test_a_shape_in_a_path_is_never_printed(tree):
    kind, value = VALUES[2]
    (tree / f"{value}.txt").write_text(VALUES[0][1])
    commit(tree)
    (tree / f"{value}.txt").chmod(0)
    try:
        checked = result(tree)
    finally:
        (tree / f"{value}.txt").chmod(0o644)
    assert checked.answer is Answer.FAILED
    assert f"<{kind}>.txt in commit" in checked.reason
    assert f"<{kind}>.txt wasn't examined" in checked.reason
    assert value not in str(checked)


def test_another_repository_inside_the_tree_is_left_to_its_own_check(tree):
    inner = tree / "inner"
    inner.mkdir()
    git(inner, "init", "--quiet")
    (inner / "part.txt").write_text(VALUES[1][1])
    commit(inner)
    assert result(tree).answer is Answer.PASSED


# A 32-hex provider key, with no prefix of its own, joined from pieces when the tests run.
HEX_KEY = "9f86d081" + "884c7d65" + "9a2feaa0" + "c55ad015"


def test_a_secret_named_key_assigned_a_literal_is_failed_and_named(tree):
    (tree / "settings.env").write_text("API" + "_KEY=" + HEX_KEY + "\n")
    finding = f"settings.env holds a secret's shape: {ASSIGNED}"
    assert_failed_without_the_value(tree, HEX_KEY, finding)


def test_a_secret_named_key_assigned_a_literal_in_the_history_is_failed(tree):
    (tree / "settings.env").write_text("API" + "_KEY=" + HEX_KEY + "\n")
    added = commit(tree)
    (tree / "settings.env").write_text("API" + "_KEY=${API" + "_KEY}\n")
    commit(tree)
    finding = f"settings.env in commit {added[:12]} holds a secret's shape: {ASSIGNED}"
    assert_failed_without_the_value(tree, HEX_KEY, finding)


def test_a_placeholder_assigned_to_a_secret_named_key_is_passed(tree):
    (tree / "settings.env").write_text("API" + "_KEY=${API" + '_KEY}\npassword = ""\n')
    assert result(tree).answer is Answer.PASSED


def cut_halfway(monkeypatch):
    """git's object listing cut off halfway through, as a read that dies partway gives it."""

    def cut(root, *arguments, **options):
        done = real_git(root, *arguments, **options)
        if arguments[:2] == ("cat-file", "--batch"):
            done.stdout = done.stdout[: len(done.stdout) // 2]
        return done

    real_git = secrets_check.git
    monkeypatch.setattr(secrets_check, "git", cut)


def test_a_history_read_that_ends_partway_is_couldnt_check(tree, monkeypatch):
    for number in range(4):
        (tree / f"part{number}.txt").write_text(f"part {number}\n" * 50)
        commit(tree)
    cut_halfway(monkeypatch)
    checked = result(tree)
    assert checked.answer is Answer.COULDNT_CHECK
    assert "git's output ended after" in checked.reason


def test_a_scanner_that_dies_halfway_is_couldnt_check(tree, monkeypatch):
    for number in range(4):
        (tree / f"part{number}.txt").write_text(f"part {number}\n")
    seen = []

    def dies_on_the_third(text):
        seen.append(text)
        if len(seen) == 3:
            raise MemoryError("made up")
        return []

    monkeypatch.setattr(secrets_check, "kinds_in", dies_on_the_third)
    checked = result(tree)
    assert checked.answer is Answer.COULDNT_CHECK
    assert len(seen) == 3
