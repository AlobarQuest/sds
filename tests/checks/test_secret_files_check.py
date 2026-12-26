import gc
import os
import subprocess
import time
import timeit
from pathlib import Path

import pytest

import sds.checks.git
import sds.checks.secret_files_check
from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.checks.secret_files import SECRET_FILES
from sds.checks.secret_files_check import (
    IGNORE_FILE,
    LONGEST_LINE_BYTES,
    check_secret_files_ignored,
)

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
    # git sets it on a folding file system such as macOS's; CI's Linux doesn't. Tests that need it
    # set it themselves.
    subprocess.run(["git", "config", "core.ignoreCase", "false"], cwd=repository, check=True)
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
    name = f"x{missing[1:]}"
    assert checked.reason == f"{missing} isn't ignored: {name}, x/{name}, sds-probe/{name}"


def test_no_gitignore_fails_every_pattern(tree):
    checked = result(tree, "")
    assert checked.answer is Answer.FAILED
    assert checked.reason.count("isn't ignored") == len(SECRET_FILES)


def test_a_pattern_ignored_only_at_the_root_is_failed(tree):
    checked = result(tree, ALL.replace("*.key", "/*.key"))
    assert checked.answer is Answer.FAILED
    assert checked.reason == (
        "*.key isn't ignored: x/x.key, sds-probe/x.key; "
        "*.key isn't ignored everywhere: x.key by .gitignore line 3"
    )


def test_a_pattern_ignored_only_below_the_root_is_failed(tree):
    (tree / "x").mkdir()
    (tree / "x" / ".gitignore").write_text("*.key\n")
    checked = result(tree, ALL.replace("*.key\n", ""))
    assert checked.answer is Answer.FAILED
    assert checked.reason == (
        "*.key isn't ignored: x.key, sds-probe/x.key; "
        "*.key isn't ignored everywhere: x/x.key by x/.gitignore line 1"
    )


def test_a_negation_that_unignores_the_probe_is_failed(tree):
    checked = result(tree, ALL + "!x.env\n")
    assert checked.answer is Answer.FAILED
    assert checked.reason.startswith("*.env isn't ignored: x.env, x/x.env, sds-probe/x.env; ")


def test_a_pattern_ignored_only_by_the_repositorys_exclude_file_is_failed(tree):
    (tree / ".git" / "info").mkdir(exist_ok=True)
    (tree / ".git" / "info" / "exclude").write_text("*.key\n")
    checked = result(tree, ALL.replace("*.key\n", ""))
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.key isn't ignored: x.key, x/x.key, sds-probe/x.key"


# Named as a tree's own is, so that only where it is tells them apart.
def test_a_pattern_ignored_only_by_a_global_excludes_file_is_failed(tree, tmp_path):
    excludes = tmp_path / "home" / ".gitignore"
    excludes.write_text("*.key\n")
    (tmp_path / "home" / ".gitconfig").write_text(f"[core]\n\texcludesFile = {excludes}\n")
    checked = result(tree, ALL.replace("*.key\n", ""))
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.key isn't ignored: x.key, x/x.key, sds-probe/x.key"


def test_a_pattern_ignored_only_by_gits_default_excludes_file_is_failed(tree, tmp_path):
    default = tmp_path / "home" / ".config" / "git" / "ignore"
    default.parent.mkdir(parents=True)
    default.write_text("*.key\n")
    checked = result(tree, ALL.replace("*.key\n", ""))
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.key isn't ignored: x.key, x/x.key, sds-probe/x.key"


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
        "no pattern of secret files was examined: git check-ignore gave 3 fields for 9 paths"
    )


def test_a_rule_for_the_first_probe_folder_doesnt_pass_the_pattern(tree):
    checked = result(tree, ALL.replace("*.key", "/*.key") + "x/\n")
    assert checked.answer is Answer.FAILED
    # git names `x/` for each pattern's probe in x, so every pattern fails there.
    assert checked.reason.endswith(
        "*.key isn't ignored: sds-probe/x.key; "
        "*.key isn't ignored everywhere: x.key by .gitignore line 3, x/x.key by .gitignore line 4"
    )


@pytest.mark.parametrize(
    ("negation", "pattern"),
    [
        ("!production.env", "*.env"),
        ("!config/*.env", "*.env"),
        ("!*.key", "*.key"),
        ("!*.passwor?", "*.password"),
        ("!production.en?", "*.env"),
        ("!*.[e]nv", "*.env"),
        ("![!a]*.key", "*.key"),
        ("!**/staging.password", "*.password"),
        ("!production.env  ", "*.env"),
        ("!production.en\\v", "*.env"),
        ("!a!b[*].key", "*.key"),
        ("!Production.ENV", "*.env"),
        ("!production.[[:lower:]]nv", "*.env"),
        ("!production.[![:digit:]]nv", "*.env"),
        ("!prod.[!E]nv", "*.env"),
        ("!prod.[\\]e]nv", "*.env"),
        ("!prod.[e/]nv", "*.env"),
        ("!prod.[]e]nv", "*.env"),
        ("!prod.[!]e]nv", "*.env"),
    ],
)
def test_a_negation_of_a_secret_file_is_failed_and_named(tree, negation, pattern):
    checked = result(tree, f"{ALL}{negation}\n")
    assert checked.answer is Answer.FAILED
    # A wide negation also un-ignores the probes, which the reason names first.
    negated = [part for part in checked.reason.split("; ") if "un-ignored" in part]
    assert negated == [f"{pattern} is un-ignored at .gitignore line 4"]


# `_negations` is called directly, so the answer under test is the reader's, with no git subprocess.
# Each listed pattern starts with *, which a folder before the last part can't stop matching.
def test_only_a_negations_last_path_part_is_matched(monkeypatch):
    monkeypatch.setattr(sds.checks.secret_files_check, "SECRET_FILES", (".env",))
    negations = sds.checks.secret_files_check._negations(IGNORE_FILE, ".env\n!config/.env\n")
    assert negations == [".env is un-ignored at .gitignore line 2"]


@pytest.mark.parametrize(
    ("line", "read"),
    [
        ("a  ", "a"),
        ("a\\ ", "a\\ "),
        ("a\\  ", "a\\ "),
        ("a\\\\ ", "a\\\\"),
        ("a\\\\\\ ", "a\\\\\\ "),
        ("  ", ""),
        ("a b", "a b"),
    ],
)
def test_a_lines_trailing_spaces_are_dropped_unless_escaped(line, read):
    assert sds.checks.secret_files_check._trim(line) == read


@pytest.mark.parametrize("negation", ["!*", "!prod*", "!prod*.*", "!*.[ekp]*"])
def test_a_negation_that_overlaps_every_pattern_fails_every_pattern(tree, negation):
    checked = result(tree, f"{ALL}{negation}\n")
    assert checked.answer is Answer.FAILED
    assert checked.reason.count("is un-ignored at .gitignore line 4") == len(SECRET_FILES)


@pytest.mark.parametrize(
    "line",
    [
        "!.env.example",
        "!keys/",
        "!x.env/",
        "\\!x.env",
        " !x.env",
        "#!x.env",
        "!*.md",
        "!*.en",
        "!README*.md",
        "!production.env\\ ",
        "!production\\*.md",
        "!production.en\\?",
        "!x.env/a.md",
    ],
)
def test_a_line_that_negates_no_secret_file_is_passed(tree, line):
    assert result(tree, f"{ALL}{line}\n").answer is Answer.PASSED


def test_a_negation_in_a_nested_gitignore_is_failed_and_named(tree):
    (tree / "deep" / "er").mkdir(parents=True)
    (tree / "deep" / "er" / ".gitignore").write_text("# kept\r\n\r\n!secret.key\r\n")
    checked = result(tree)
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.key is un-ignored at deep/er/.gitignore line 3"


def test_a_negation_after_a_byte_order_mark_is_failed(tree):
    (tree / "sub").mkdir()
    (tree / "sub" / ".gitignore").write_text("\ufeff!x.env\n", encoding="utf-8")
    checked = result(tree)
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.env is un-ignored at sub/.gitignore line 1"


def test_a_negation_in_an_ignored_gitignore_is_failed(tree):
    (tree / "sub").mkdir()
    (tree / "sub" / ".gitignore").write_text("!production.env\n")
    checked = result(tree, f"{ALL}/sub/.gitignore\n")
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.env is un-ignored at sub/.gitignore line 1"


def test_a_gitignore_with_unmerged_changes_is_read_once(tree):
    # Named here: the fixture's empty HOME leaves git no identity, and CI's git won't guess one.
    def git(*arguments):
        named = ("-c", "user.name=t", "-c", "user.email=t@t", "-c", "merge.conflictStyle=merge")
        return subprocess.run(["git", *named, *arguments], cwd=tree, capture_output=True)

    (tree / ".gitignore").write_text(ALL)
    assert git("add", ".gitignore").returncode == 0
    assert git("commit", "-q", "-m", "base").returncode == 0
    assert git("checkout", "-q", "-b", "other").returncode == 0
    (tree / ".gitignore").write_text(f"{ALL}!a.env\n")
    assert git("commit", "-q", "-am", "other").returncode == 0
    assert git("checkout", "-q", "-").returncode == 0
    (tree / ".gitignore").write_text(f"{ALL}!b.env\n")
    assert git("commit", "-q", "-am", "this").returncode == 0
    # Exit 1: the merge stopped on a conflict, which leaves the file unmerged.
    assert git("merge", "-q", "other").returncode == 1
    checked = run_check("secret files", lambda: check_secret_files_ignored(tree))
    assert checked.answer is Answer.FAILED
    # The file holds both sides between conflict markers, and git lists it once for each version.
    assert checked.reason == (
        "*.env is un-ignored at .gitignore line 5; *.env is un-ignored at .gitignore line 7"
    )


def test_a_negation_in_a_gitignore_inside_an_ignored_folder_is_passed(tree):
    (tree / "build").mkdir()
    (tree / "build" / ".gitignore").write_text("!x.env\n")
    assert result(tree, f"{ALL}/build/\n").answer is Answer.PASSED


def test_a_negation_in_a_tracked_gitignore_inside_an_ignored_folder_is_failed(tree):
    (tree / "build").mkdir()
    (tree / "build" / ".gitignore").write_text("!x.env\n")
    subprocess.run(["git", "add", "build/.gitignore"], cwd=tree, check=True)
    checked = result(tree, f"{ALL}/build/\n")
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.env is un-ignored at build/.gitignore line 1"


def test_an_unreadable_gitignore_is_couldnt_check_and_named(tree, monkeypatch):
    (tree / "sub").mkdir()
    (tree / "sub" / ".gitignore").write_text("*.env\n")
    read_bytes = Path.read_bytes

    def refused(path):
        if path.parent.name == "sub":
            raise PermissionError(13, "Permission denied")
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", refused)
    checked = result(tree)
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == "sub/.gitignore can't be read: Permission denied"


def test_a_gitignore_that_isnt_a_regular_file_is_couldnt_check_and_not_read(tree):
    # A FIFO or a device would hold the read without end; /dev/null shows the same guard and ends.
    (tree / "sub").mkdir()
    (tree / "sub" / ".gitignore").symlink_to("/dev/null")
    checked = result(tree)
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == "sub/.gitignore can't be read: it isn't a regular file"


def test_a_gitignore_that_isnt_a_regular_file_inside_an_ignored_folder_is_passed(tree):
    (tree / "build").mkdir()
    (tree / "build" / ".gitignore").symlink_to("/dev/null")
    assert result(tree, f"{ALL}/build/\n").answer is Answer.PASSED


def test_a_long_negation_is_read(tree):
    checked = result(tree, f"{ALL}!{'a' * 5000}.env\n")
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.env is un-ignored at .gitignore line 4"


def test_a_tracked_gitignore_deleted_from_the_tree_is_couldnt_check(tree):
    (tree / "sub").mkdir()
    (tree / "sub" / ".gitignore").write_text("*.env\n")
    subprocess.run(["git", "add", "sub/.gitignore"], cwd=tree, check=True)
    (tree / "sub" / ".gitignore").unlink()
    checked = result(tree)
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == "sub/.gitignore can't be read: No such file or directory"


@pytest.mark.parametrize("command", ["check-ignore", "ls-files"])
def test_git_running_past_its_limit_is_couldnt_check(tree, monkeypatch, command):
    run = subprocess.run

    def limited(arguments, **options):
        if command in arguments:
            raise subprocess.TimeoutExpired(arguments, options["timeout"])
        return run(arguments, **options)

    monkeypatch.setattr(sds.checks.git.subprocess, "run", limited)
    checked = result(tree)
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == (
        f"no pattern of secret files was examined: git {command} ran past "
        f"{sds.checks.git.SECONDS} seconds"
    )


def ignored_except_keys(key_rules):
    return ALL.replace("*.key\n", "".join(f"{rule}\n" for rule in key_rules))


def test_rules_that_ignore_every_probe_but_not_every_depth_are_failed(tree):
    checked = result(tree, ignored_except_keys(["/*.key", "/*/*.key"]))
    assert checked.answer is Answer.FAILED
    assert checked.reason == (
        "*.key isn't ignored everywhere: x.key by .gitignore line 3, x/x.key by .gitignore line 4, "
        "sds-probe/x.key by .gitignore line 4"
    )


@pytest.mark.parametrize("rule", ["x.key", "x*", "?.key", "*.[k]ey", "*[x]*"])
def test_a_rule_that_ignores_the_probes_but_not_every_name_is_failed(tree, rule):
    checked = result(tree, ignored_except_keys([rule]))
    assert checked.answer is Answer.FAILED
    assert "*.key isn't ignored everywhere: x.key by .gitignore line 3" in checked.reason


@pytest.mark.parametrize("rule", ["prod*.key", "config/*.key", "*.key/", "\\*.key"])
def test_a_rule_that_misses_the_probes_is_failed(tree, rule):
    checked = result(tree, ignored_except_keys([rule]))
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.key isn't ignored: x.key, x/x.key, sds-probe/x.key"


@pytest.mark.parametrize(
    "rule",
    [
        "*.key",
        "**/*.key",
        "/**/*.key",
        "**/**/*.key",
        "*",
        "**",
        "**/**",
        "*key",
        "?*",
        "*?",
        "*.k*",
        "*.ke?",
    ],
)
def test_a_rule_that_ignores_every_name_at_every_depth_is_passed(tree, rule):
    assert result(tree, ignored_except_keys([rule])).answer is Answer.PASSED


def test_a_case_folding_git_doesnt_pass_a_rule_in_another_case(tree):
    subprocess.run(["git", "config", "core.ignoreCase", "true"], cwd=tree, check=True)
    checked = result(tree, ignored_except_keys(["*.KEY"]))
    assert checked.answer is Answer.FAILED
    assert checked.reason.startswith("*.key isn't ignored everywhere: x.key by .gitignore line 3")


# git names the last rule that matches, so a narrower rule after a wide one hides it.
def test_a_narrower_rule_after_a_wide_one_is_failed(tree):
    checked = result(tree, ignored_except_keys(["*.key", "/*.key"]))
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.key isn't ignored everywhere: x.key by .gitignore line 4"


# A deeper .gitignore outranks the root's, so the same rule repeated there hides the root's.
def test_a_rule_repeated_in_a_nested_gitignore_is_failed(tree):
    (tree / "x").mkdir()
    (tree / "x" / ".gitignore").write_text("*.key\n")
    checked = result(tree)
    assert checked.answer is Answer.FAILED
    assert checked.reason == "*.key isn't ignored everywhere: x/x.key by x/.gitignore line 1"


# git names a rule only when it matches a probe, so no probe can tell these apart.
def test_a_rule_that_matches_the_bare_suffix_but_not_a_longer_name_doesnt_cover_it():
    tokens = sds.checks.secret_files_check._tokens
    every_name = sds.checks.secret_files_check._every_name
    assert every_name(tokens("*.key"), tokens(".key")) is True
    assert every_name(tokens(".key*"), tokens(".key")) is False


def test_every_pattern_is_a_star_then_characters_that_stand_for_themselves():
    # The coverage reading relies on this shape; a pattern of another shape needs a new reading.
    for pattern in SECRET_FILES:
        assert pattern.startswith("*")
        assert not any(c in pattern[1:] for c in "*?[\\/")


# Each long line is a head, a part repeated, and a tail, so it can be read at a tenth of its length.
LONG_LINES = [
    ("!", "[", 20000, ""),
    ("!", "[\\]", 20000, ""),
    ("!", "[[:", 20000, ""),
    ("!a", " ", 200000, "a"),
    ("*", "[", 20000, ""),
]
TIMES_LONGER = 10
# Linear time is a ratio of 10 at ten times the length, and quadratic is 100. The bound sits
# between them on a log scale, so a slow runner or a little noise can't reach it and a quadratic
# reader can't stay under it.
MOST_RATIO = 10**1.5
# Each line's readers are timed over enough calls to take this long, so the time is well above the
# clock's noise.
LEAST_SECONDS = 0.03
RUNS = 3


def long_line(head, part, count, tail):
    return f"{head}{part * count}{tail}"


def over_the_bound(ignore_file, number):
    bound = f"longer than {LONGEST_LINE_BYTES} bytes"
    return f"{ignore_file} line {number} is {bound}, so git wasn't asked"


def at_the_bound(head, part, count, tail):
    """The shape's line cut to the longest the check hands to git."""
    return long_line(head, part, count, tail)[: LONGEST_LINE_BYTES - len(tail)] + tail


def git_calls(monkeypatch):
    """The arguments of each git the check runs, which still run."""
    calls = []
    run = subprocess.run

    def recorded(arguments, **options):
        calls.append(arguments)
        return run(arguments, **options)

    monkeypatch.setattr(sds.checks.git.subprocess, "run", recorded)
    return calls


@pytest.mark.parametrize("shape", LONG_LINES)
def test_a_line_as_long_as_the_bound_is_passed(tree, shape):
    line = at_the_bound(*shape)
    assert len(line.encode()) == LONGEST_LINE_BYTES
    assert result(tree, f"{ALL}{line}\n").answer is Answer.PASSED


def test_a_line_of_multibyte_characters_as_long_as_the_bound_is_passed(tree):
    line = "é" * (LONGEST_LINE_BYTES // 2)
    assert len(line.encode()) == LONGEST_LINE_BYTES
    assert result(tree, f"{ALL}{line}\n").answer is Answer.PASSED


@pytest.mark.parametrize("shape", LONG_LINES)
def test_a_line_longer_than_the_bound_is_couldnt_check_and_named(tree, shape):
    line = long_line(*shape)
    assert len(line.encode()) > LONGEST_LINE_BYTES
    checked = result(tree, f"{ALL}{line}\n")
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == over_the_bound(".gitignore", 4)


def test_one_byte_over_the_bound_is_couldnt_check_and_doesnt_quote_the_line(tree):
    checked = result(tree, f"{ALL}{'a' * LONGEST_LINE_BYTES}b\n")
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == over_the_bound(".gitignore", 4)


def test_a_line_under_the_bound_in_characters_but_over_it_in_bytes_is_couldnt_check(tree):
    line = "é" * (LONGEST_LINE_BYTES // 2 + 1)
    assert len(line) < LONGEST_LINE_BYTES < len(line.encode())
    checked = result(tree, f"{ALL}{line}\n")
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == over_the_bound(".gitignore", 4)


def test_over_the_bound_git_reads_no_rule(tree, monkeypatch):
    calls = git_calls(monkeypatch)
    checked = result(tree, f"{ALL}{'a' * (LONGEST_LINE_BYTES + 1)}\n")
    assert checked.answer is Answer.COULDNT_CHECK
    assert [call for call in calls if "ls-files" in call or "check-ignore" in call] == [
        ["git", "ls-files", "--cached", "--others", "-z", "--", f":(glob)**/{IGNORE_FILE}"]
    ]


def test_under_the_bound_git_is_asked_as_before(tree, monkeypatch):
    calls = git_calls(monkeypatch)
    assert result(tree).answer is Answer.PASSED
    assert sum("--exclude-standard" in call for call in calls) == 2
    assert sum("check-ignore" in call for call in calls) == 1


def test_a_long_line_in_a_second_gitignore_is_couldnt_check(tree):
    (tree / "sub").mkdir()
    (tree / "sub" / ".gitignore").write_text(f"*.env\n\n{'a' * (LONGEST_LINE_BYTES + 1)}\n")
    checked = result(tree)
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == over_the_bound("sub/.gitignore", 3)


def test_a_long_line_in_a_gitignore_inside_an_ignored_folder_is_couldnt_check(tree):
    # git wouldn't read this file, but the bound is applied before git says which files it reads.
    (tree / "build").mkdir()
    (tree / "build" / ".gitignore").write_text(f"{'a' * (LONGEST_LINE_BYTES + 1)}\n")
    checked = result(tree, f"{ALL}/build/\n")
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == over_the_bound("build/.gitignore", 1)


def seconds(read, line, calls):
    """This thread's own processor time for `calls` reads of the line.

    `timeit` turns the garbage collector off. It starts by how many objects are made, so the longer
    line sets it off more often, and it walks what every test before this one left: its time grows
    with the suite, not with the reader."""
    return timeit.timeit(lambda: read(line), timer=time.thread_time, number=calls)


def assert_grows_with_the_line(read, shape):
    """The shorter and the longer line are timed in turn, and the fastest of each one's `RUNS`
    counts. The shorter is read more times, so a reader in linear time takes as long over each, and
    other work on the machine is as likely to slow one as the other."""
    head, part, count, tail = shape
    shorter, longer = long_line(head, part, count // TIMES_LONGER, tail), long_line(*shape)
    calls = 1
    while seconds(read, shorter, calls * TIMES_LONGER) < LEAST_SECONDS:
        calls *= 2
    timed = [
        (seconds(read, shorter, calls * TIMES_LONGER), seconds(read, longer, calls))
        for _ in range(RUNS)
    ]
    shorter_seconds, longer_seconds = (min(each) for each in zip(*timed, strict=True))
    ratio = TIMES_LONGER * longer_seconds / shorter_seconds
    assert ratio < MOST_RATIO


# The check's readers of a line, called without git, so the time measured is theirs alone.
# `_negations` reads every line; git names none of the five long lines for a probe, so `_covers`
# reads none of them. The next test reads one it does.
@pytest.mark.parametrize("shape", LONG_LINES)
def test_a_lines_readers_take_time_that_grows_with_its_length(shape):
    negations = sds.checks.secret_files_check._negations
    assert_grows_with_the_line(lambda line: negations(IGNORE_FILE, line), shape)


def test_a_reader_whose_time_grows_with_the_square_of_the_line_fails():
    def compares_each_with_each(line):
        return sum(1 for one in line for other in line if one == other)

    with pytest.raises(AssertionError):
        assert_grows_with_the_line(compares_each_with_each, ("", "a", 2000, ""))


def test_the_collector_doesnt_run_while_a_reader_is_timed():
    running = set()

    def notes_the_collector(line):
        running.add(gc.isenabled())
        return line.count("a")

    assert gc.isenabled()
    assert_grows_with_the_line(notes_the_collector, ("", "a", 200000, ""))
    assert running == {False}
    assert gc.isenabled()


def test_a_rules_leading_folders_take_time_that_grows_with_its_length():
    covers = sds.checks.secret_files_check._covers
    pattern = SECRET_FILES[0]
    shape = ("", "**/", 200000, pattern)
    assert_grows_with_the_line(lambda line: covers((IGNORE_FILE, "1", line), pattern), shape)


# `_covers` is called directly, so the answer under test is the reader's, with no git subprocess.
# By `git check-ignore`, each rule read as covering ignores every probe, and each other rule leaves
# one un-ignored, but the two marked: the reading understates them, so the check fails them.
@pytest.mark.parametrize(
    ("source", "rule", "covers"),
    [
        pytest.param(IGNORE_FILE, "*.env", True, id="no-slash"),
        pytest.param(IGNORE_FILE, "**/*.env", True, id="leading-any-depth"),
        pytest.param(IGNORE_FILE, "/**/*.env", True, id="rooted-any-depth"),
        pytest.param(IGNORE_FILE, "**/**/**/*.env", True, id="repeated-any-depth"),
        pytest.param(IGNORE_FILE, "/**/**/*.env", True, id="rooted-repeated-any-depth"),
        pytest.param(IGNORE_FILE, "**", True, id="bare-double-star"),
        pytest.param(IGNORE_FILE, "**.env", True, id="double-star-name"),
        pytest.param(IGNORE_FILE, "**/", False, id="folders-only"),
        pytest.param(IGNORE_FILE, "**/sub/*.env", False, id="folder-left-after-the-cut"),
        pytest.param(IGNORE_FILE, "a/**/*.env", False, id="any-depth-not-leading"),
        # gitignore(5): a trailing `/**` matches everything inside, here the root; git agrees.
        pytest.param(IGNORE_FILE, "/**", False, id="rooted-trailing-double-star"),
        # gitignore(5) reads `***` as plain asterisks, bound to one folder; git ignores every probe.
        pytest.param(IGNORE_FILE, "***/*.env", False, id="triple-star-folder"),
        pytest.param("sub/.gitignore", "*.env", False, id="nested-gitignore"),
    ],
)
def test_how_a_rules_double_stars_are_read(source, rule, covers):
    pattern = SECRET_FILES[0]
    assert sds.checks.secret_files_check._covers((source, "1", rule), pattern) is covers
