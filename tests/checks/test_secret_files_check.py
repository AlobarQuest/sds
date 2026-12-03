import os
import subprocess

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.checks.secret_files import SECRET_FILES
from sds.checks.secret_files_check import check_secret_files_ignored

ALL = "".join(f"{pattern}\n" for pattern in SECRET_FILES)


@pytest.fixture
def tree(tmp_path, monkeypatch):
    # The person's own excludes stay out of these tests; the ones that need some write their own.
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    repository = tmp_path / "tree"
    repository.mkdir()
    subprocess.run(["git", "init", "--quiet"], cwd=repository, check=True)
    return repository


def result(tree, ignored=ALL):
    (tree / ".gitignore").write_text(ignored)
    return run_check("secret files", lambda: check_secret_files_ignored(tree))


def test_every_pattern_ignored_is_passed(tree):
    checked = result(tree)
    assert checked.answer is Answer.PASSED
    assert checked.examined == f"{len(SECRET_FILES)} patterns of secret files"


def test_a_pattern_ignored_by_a_wider_one_is_passed(tree):
    assert result(tree, "*.env\n*.password\n*key\n").answer is Answer.PASSED


@pytest.mark.parametrize("missing", SECRET_FILES)
def test_a_missing_pattern_is_failed_and_named(tree, missing):
    checked = result(tree, "".join(f"{p}\n" for p in SECRET_FILES if p != missing))
    assert checked.answer is Answer.FAILED
    assert checked.reason == f"{missing} isn't ignored: x{missing[1:]}, x/x{missing[1:]}"


def test_no_gitignore_fails_every_pattern(tree):
    checked = result(tree, "")
    assert checked.answer is Answer.FAILED
    assert checked.reason.count("isn't ignored") == len(SECRET_FILES)


def test_a_pattern_ignored_only_at_the_root_is_failed(tree):
    checked = result(tree, ALL.replace("*.key", "/*.key"))
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.key isn't ignored: x/x.key"


def test_a_pattern_ignored_only_below_the_root_is_failed(tree):
    (tree / "x").mkdir()
    (tree / "x" / ".gitignore").write_text("*.key\n")
    checked = result(tree, ALL.replace("*.key\n", ""))
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.key isn't ignored: x.key"


def test_a_negation_that_unignores_the_probe_is_failed(tree):
    checked = result(tree, ALL + "!x.env\n")
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.env isn't ignored: x.env, x/x.env"


def test_a_pattern_ignored_only_by_the_repositorys_exclude_file_is_failed(tree):
    (tree / ".git" / "info").mkdir(exist_ok=True)
    (tree / ".git" / "info" / "exclude").write_text("*.key\n")
    checked = result(tree, ALL.replace("*.key\n", ""))
    assert checked.answer is Answer.FAILED
    assert checked.reason.startswith("*.key isn't ignored")


# Named as a tree's own is, so that only where it is tells them apart.
def test_a_pattern_ignored_only_by_a_global_excludes_file_is_failed(tree, tmp_path):
    excludes = tmp_path / "home" / ".gitignore"
    excludes.write_text("*.key\n")
    (tmp_path / "home" / ".gitconfig").write_text(f"[core]\n\texcludesFile = {excludes}\n")
    checked = result(tree, ALL.replace("*.key\n", ""))
    assert checked.answer is Answer.FAILED
    assert checked.reason.startswith("*.key isn't ignored")


def test_a_pattern_ignored_only_by_gits_default_excludes_file_is_failed(tree, tmp_path):
    default = tmp_path / "home" / ".config" / "git" / "ignore"
    default.parent.mkdir(parents=True)
    default.write_text("*.key\n")
    checked = result(tree, ALL.replace("*.key\n", ""))
    assert checked.answer is Answer.FAILED
    assert checked.reason.startswith("*.key isn't ignored")


def test_a_callers_git_variables_dont_choose_the_repository(tree, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))
    assert result(tree).answer is Answer.PASSED


def test_a_folder_that_isnt_a_repositorys_top_is_couldnt_check(tree):
    inner = tree / "inner"
    inner.mkdir()
    (inner / ".gitignore").write_text(ALL)
    checked = run_check("secret files", lambda: check_secret_files_ignored(inner))
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == (
        f"no pattern of secret files was examined: {inner} isn't the top of a git repository"
    )


def test_a_folder_outside_any_repository_is_couldnt_check(tmp_path):
    checked = run_check("secret files", lambda: check_secret_files_ignored(tmp_path))
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason.startswith("no pattern of secret files was examined: git rev-parse")


def shim_check_ignore(tmp_path, monkeypatch, run):
    """Put a git first on the PATH whose check-ignore runs `run`. It passes on anything else."""
    shim = tmp_path / "shim"
    shim.mkdir()
    real = subprocess.run(["which", "git"], capture_output=True, text=True).stdout.strip()
    script = shim / "git"
    script.write_text(
        '#!/bin/sh\nfor a in "$@"; do\n'
        f'  if [ "$a" = check-ignore ]; then {run}; fi\n'
        f'done\nexec "{real}" "$@"\n'
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{shim}{os.pathsep}{os.environ['PATH']}")


def test_git_failing_is_couldnt_check(tree, tmp_path, monkeypatch):
    shim_check_ignore(tmp_path, monkeypatch, 'echo "fatal: broken" >&2; exit 128')
    checked = result(tree)
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == (
        "no pattern of secret files was examined: git check-ignore exited 128: fatal: broken"
    )


def test_an_answer_that_cant_be_read_is_couldnt_check(tree, tmp_path, monkeypatch):
    shim_check_ignore(tmp_path, monkeypatch, "printf '.gitignore\\0001\\000*.env\\000'; exit 0")
    checked = result(tree)
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == (
        "no pattern of secret files was examined: git check-ignore gave 3 fields for 6 paths"
    )
