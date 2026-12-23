"""Drive the real `make check` in copies of this tree.

A copy leaves out this file. If it didn't, `make check` in the copy would copy and run itself
without end.

Only the clean tree's proof runs `make check` over a whole copy. Every other proof runs it in a
cut-down copy, which also leaves out the areas' test files, `tests/checks/` among them. A cut-down
copy keeps each file that an entry on the list of word exceptions or the list of recorded failures
names, the files in `KEPT` that a proof relies on, every file in their areas that isn't a test
file, such as a `conftest.py`, and, in turn, each `conftest.py` above a kept file and each one a
kept file imports, so that each entry still names something that runs. The proofs'
time then doesn't grow with the tests, and the clean tree's proof still finds a failure that only
those tests show.

A proof reads the answers of its own tests and of the files in `KEPT`, never those of the other
tests in `tests/checks/`, so a cut-down copy doesn't run them: the clean tree's proof does. A proof
that comes to rely on another test file adds it to `KEPT`.

A proof whose `types` answer doesn't depend on real pyright may take `stand_in_copy`
instead of `copy`. Real pyright is the default.
"""

import ast
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

import pytest

from sds.checks.pytest_check import NOT_TEST_FILES
from sds.checks.recorded_failures import LIST as RECORDED
from sds.checks.recorded_failures import read_recorded_failures
from sds.checks.rule_names import EVERY_RULE
from sds.checks.tested_rules_check import LIST as WITHOUT_TESTS
from sds.checks.word_exceptions import EXCEPTIONS, read_exceptions
from sds.checks.word_list import LIST, read_list

ROOT = Path(__file__).parents[2]
LEFT_OUT = Path(__file__).relative_to(ROOT)
# The list's real entries. A copy holds them, and a proof's own entry adds to them.
ALREADY = read_recorded_failures(ROOT)
# The test files of `tests/checks/` that a cut-down copy keeps, because a proof relies on them. A
# filter proof leaves out the first by name, and `-k combine` selects only some of its tests. The
# second fails when the list of words is missing or empty.
FILTERED = PurePosixPath("tests/checks/test_result.py")
READS_THE_WORDS = PurePosixPath("tests/checks/test_word_list.py")
KEPT = {FILTERED, READS_THE_WORDS}
NAMES = (
    "lint",
    "format",
    "types",
    "suppressions",
    "tests",
    "rule tests",
    "areas",
    "words",
    "secrets",
    "secret files",
    "pins",
    "image pins",
    "exception text",
    "secret names",
)
COULDNT = "couldn't check"
# Make's own line. Some versions name the file and line, and a nested Make gives its level.
MAKE_ERROR = re.compile(
    r"^make(?:\[\d+\])?: \*\*\* \[(?:Makefile:\d+: )?check\] Error (\d+)$", re.M
)
CALLERS = ("GIT_", "MAKE", "MFLAGS", "PYTEST_", "PYTHON", "UV_PROJECT", "VIRTUAL_ENV")


def clean_environment():
    kept = {name: value for name, value in os.environ.items() if not name.startswith(CALLERS)}
    folders = kept["PATH"].split(os.pathsep)
    outer = str(ROOT / ".venv" / "bin")
    return kept | {"PATH": os.pathsep.join(folder for folder in folders if folder != outer)}


def run(*command, cwd, **environment):
    return subprocess.run(
        command,
        cwd=cwd,
        env=clean_environment() | environment,
        capture_output=True,
        text=True,
        timeout=600,
    )


def must(*command, cwd, **environment):
    done = run(*command, cwd=cwd, **environment)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout.strip()


def archive_tree(scratch):
    """Archive the tree as it is, with new files. The index and its objects stay in the scratch."""
    objects = scratch / "objects"
    objects.mkdir()
    real = Path(must("git", "rev-parse", "--git-path", "objects", cwd=ROOT))
    git = {
        "GIT_INDEX_FILE": str(scratch / "index"),
        "GIT_OBJECT_DIRECTORY": str(objects),
        "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(ROOT / real),
    }
    must("git", "read-tree", "HEAD", cwd=ROOT, **git)
    must("git", "add", "--all", cwd=ROOT, **git)
    tree = must("git", "write-tree", cwd=ROOT, **git)
    archive = scratch / "tree.tar"
    left_out = f":(exclude){LEFT_OUT.as_posix()}"
    must("git", "archive", f"--output={archive}", tree, "--", ".", left_out, cwd=ROOT, **git)
    return archive


def named_by_the_lists():
    """The files that an entry on the list of word exceptions or of recorded failures names."""
    tests = {test.split("::")[0] for test in read_recorded_failures(ROOT)}
    return {PurePosixPath(path) for path in tests | {entry.file for entry in read_exceptions(ROOT)}}


def is_in_an_areas_tests(path):
    """Whether a path is below `tests/<area>/`."""
    return path.parts[0] == "tests" and len(path.parts) > 2


def is_a_test_file(path):
    return path.suffix == ".py" and path.name not in NOT_TEST_FILES


def kept_in_the_tests(texts, named):
    """The files below `tests/<area>/` that a cut-down copy keeps: the named files, every file in
    their areas that isn't a test file, and, until nothing more is added, each `conftest.py` above
    a kept file and each file that isn't a test file that a kept file imports from `tests`.
    `texts` holds each file of the archive below `tests/` with its bytes."""
    kept = {path for path in texts if is_in_an_areas_tests(path) and path in named}
    kept |= {
        path
        for path in texts
        if is_in_an_areas_tests(path)
        and not is_a_test_file(path)
        and any(file.parts[:2] == path.parts[:2] for file in named)
    }
    waiting = list(kept)
    while waiting:
        path = waiting.pop()
        found = set(conftests_above(path, texts))
        if path.suffix == ".py":
            found |= {file for file in imported(texts[path], texts) if not is_a_test_file(file)}
        for file in found - kept:
            kept.add(file)
            waiting.append(file)
    return kept


def conftests_above(path, texts):
    for parent in path.parents:
        conftest = parent / "conftest.py"
        if conftest in texts and conftest != path:
            yield conftest


def imported(text, texts):
    """The files of `texts` that the imports from `tests` in the Python source `text` name, as a
    module or as a name in one."""
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("tests"):
            modules = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
        elif isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names if alias.name.startswith("tests")]
        else:
            continue
        for module in modules:
            stem = PurePosixPath(*module.split("."))
            for file in (stem.with_suffix(".py"), stem / "__init__.py"):
                if file in texts:
                    yield file


def is_cut(name, kept):
    """Whether a cut-down copy leaves out this file or directory of the archive: one below
    `tests/<area>/` that isn't kept and holds nothing kept."""
    path = PurePosixPath(name)
    if not is_in_an_areas_tests(path):
        return False
    return not any(file.is_relative_to(path) for file in kept)


def cut_down(archive, named, cut):
    """Write to `cut` the archive without the areas' tests, but for what `kept_in_the_tests`
    keeps. It has to hold a test file."""
    with tarfile.open(archive) as whole, tarfile.open(cut, "w") as part:
        members = whole.getmembers()
        texts = {
            PurePosixPath(member.name): read_member(whole, member)
            for member in members
            if member.isfile() and member.name.startswith("tests/")
        }
        kept = kept_in_the_tests(texts, named)
        for member in members:
            if not is_cut(member.name, kept):
                part.addfile(member, whole.extractfile(member) if member.isfile() else None)
    tests = [path for path in files_in_archive(cut) if path.parts[0] == "tests"]
    assert [path for path in tests if is_a_test_file(path)], f"{cut} holds no test file"
    return cut


def read_member(archive, member):
    file = archive.extractfile(member)
    assert file is not None, member.name
    return file.read()


def files_in_archive(archive):
    with tarfile.open(archive) as tree:
        return {PurePosixPath(member.name) for member in tree.getmembers() if member.isfile()}


@pytest.fixture(scope="module")
def archive(tmp_path_factory):
    return archive_tree(tmp_path_factory.mktemp("archive"))


@pytest.fixture(scope="module")
def cut_archive(archive):
    return cut_down(archive, named_by_the_lists() | KEPT, archive.with_name("cut.tar"))


GIT = ("git", "-c", "commit.gpgsign=false", "-c", "user.name=SDS", "-c", "user.email=s@example.com")


def commit_all(root, message):
    must(*GIT, "add", "--all", cwd=root)
    must(*GIT, "commit", "--quiet", "--allow-empty", "-m", message, cwd=root)
    return must(*GIT, "rev-parse", "HEAD", cwd=root)


def copy_of(archive, tmp_path):
    root = tmp_path / "copy"
    root.mkdir()
    must("tar", "-x", "-f", str(archive), "-C", str(root), cwd=root)
    # The secrets check reads git's history, so a copy is a repository of one commit.
    must(*GIT, "init", "--quiet", cwd=root)
    commit_all(root, "A copy.")
    must("uv", "sync", "--frozen", "--quiet", cwd=root)
    yield root
    shutil.rmtree(root)


@pytest.fixture
def whole_copy(archive, tmp_path):
    yield from copy_of(archive, tmp_path)


@pytest.fixture
def copy(cut_archive, tmp_path):
    for root in copy_of(cut_archive, tmp_path):
        write_a_test_for_each_rule(root)
        yield root


def write_a_test_for_each_rule(root):
    """A cut-down copy leaves out the rules' tests, and `make check` fails a rule with none."""
    folder = root / "tests" / "checks" / "each_rule"
    folder.mkdir()
    for rule in EVERY_RULE:
        name = f"test_{str(rule).replace(' ', '_')}"
        (folder / f"{name}.py").write_text(f"def {name}_has_a_test():\n    pass\n")


# Pyright's passing report. The count is the types check's own count of the files on disk, so the
# report never falls short of it.
STAND_IN = """#!{python} -I
import json
from pathlib import Path

from sds.checks.static_checks import _python_files

count = len(_python_files(Path.cwd()))
print(json.dumps({{"summary": {{"filesAnalyzed": count}}, "generalDiagnostics": []}}))
"""


@pytest.fixture
def stand_in_copy(copy):
    """A cut-down copy whose `.venv/bin/pyright` is a stand-in that passes every file.

    Pyright takes most of a proof's time, and a proof that takes this fixture asserts on another
    check, with a change that real pyright passes. `make check` still runs whole: only the tool at
    the path the types check runs is different. A proof whose `types` answer matters must take
    `copy`, which keeps real pyright, and so does a proof that's unsure: that only costs time.
    """
    tool = copy / ".venv" / "bin" / "pyright"
    # uv can hard-link a tool to its cache, so writing into the file would break every .venv.
    tool.unlink()
    tool.write_text(STAND_IN.format(python=copy / ".venv" / "bin" / "python"))
    tool.chmod(0o755)
    return copy


class Checked:
    def __init__(self, root, **environment):
        done = run("make", "check", cwd=root, **environment)
        # A person reads these with `pytest -s`, and pytest shows them when a proof fails.
        print(done.stdout + done.stderr)
        self.make_code = done.returncode
        self.lines = done.stdout.splitlines()
        self.recipe_code = self._recipe_code(done.stderr)

    def _recipe_code(self, stderr):
        if self.make_code == 0:
            return 0
        errors = MAKE_ERROR.findall(stderr)
        assert len(errors) == 1, stderr
        return int(errors[0])

    def line(self, name):
        (line,) = [line for line in self.lines if line.startswith(f"{name}: ")]
        return line.removeprefix(f"{name}: ")

    def answers(self):
        pattern = re.compile(r"passed|failed|couldn't check")
        found = {}
        for name in NAMES:
            match = pattern.match(self.line(name))
            assert match, self.lines
            found[name] = match[0]
        return found

    def assert_answers(self, recipe_code, combined, **others):
        assert self.answers() == dict.fromkeys(NAMES, "passed") | others
        self.assert_combined(recipe_code, combined)

    def assert_combined(self, recipe_code, combined):
        assert self.lines[-1].startswith(f"all checks: {combined}")
        assert self.recipe_code == recipe_code
        assert (self.make_code == 0) is (recipe_code == 0)


def test_the_clean_tree_is_passed(whole_copy):
    checked = Checked(whole_copy)
    checked.assert_answers(0, "passed")
    assert re.match(r"passed \([1-9]\d* tests collected", checked.line("tests"))
    assert checked.line("recorded failures") == f"{len(ALREADY)} failed"


def test_lint_is_failed(stand_in_copy):
    (stand_in_copy / "src/sds/verify/part.py").write_text("import os\n")
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", lint="failed")
    assert "F401" in checked.line("lint")


def test_format_is_failed(stand_in_copy):
    (stand_in_copy / "src/sds/verify/part.py").write_text("x = [1,2]\n")
    Checked(stand_in_copy).assert_answers(1, "failed", format="failed")


def test_types_is_failed(copy):
    (copy / "src/sds/verify/part.py").write_text('x: int = "one"\n')
    Checked(copy).assert_answers(1, "failed", types="failed")


def write_test(copy, text):
    path = copy / "tests" / "verify" / "test_part.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


UNUSED_IMPORT = "import os\n"
TURNED_OFF = 'lint.select = ["E"]\n'


def test_a_folders_own_configuration_is_failed_and_lint_still_runs(stand_in_copy):
    (stand_in_copy / "src/sds/verify/ruff.toml").write_text(TURNED_OFF)
    (stand_in_copy / "src/sds/verify/part.py").write_text(UNUSED_IMPORT)
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", lint="failed", suppressions="failed")
    assert "src/sds/verify/ruff.toml is a second" in checked.line("suppressions")


def test_a_second_pyright_configuration_is_failed_and_types_still_runs(copy):
    (copy / "pyrightconfig.json").write_text('{"ignore": ["src"]}\n')
    (copy / "src/sds/verify/part.py").write_text('x: int = "one"\n')
    checked = Checked(copy)
    # The areas check fails it too, because a JSON file outside the areas is code.
    checked.assert_answers(1, "failed", types="failed", suppressions="failed", areas="failed")


def test_a_file_wide_suppression_comment_is_failed(stand_in_copy):
    (stand_in_copy / "src/sds/verify/part.py").write_text(f"# ruff: noqa\n{UNUSED_IMPORT}")
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", suppressions="failed")
    assert "src/sds/verify/part.py:1" in checked.line("suppressions")


def test_no_test_database_is_couldnt_check(stand_in_copy):
    checked = Checked(stand_in_copy, SDS_TEST_DATABASE="")
    checked.assert_answers(3, COULDNT, tests=COULDNT)
    assert "SDS_TEST_DATABASE isn't set" in checked.line("tests")


def test_a_rule_with_no_test_and_no_entry_is_failed(stand_in_copy):
    (stand_in_copy / "tests/checks/each_rule/test_rule_1.py").unlink()
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", **{"rule tests": "failed"})
    assert "rule 1 has no test" in checked.line("rule tests")


def test_a_missing_list_of_rules_with_no_test_is_couldnt_check(stand_in_copy):
    (stand_in_copy / WITHOUT_TESTS).unlink()
    Checked(stand_in_copy).assert_answers(3, COULDNT, **{"rule tests": COULDNT})


def test_a_failing_test_is_failed(stand_in_copy):
    write_test(stand_in_copy, "def test_bad():\n    assert 1 == 2\n")
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", tests="failed")
    assert "test_bad" in checked.line("tests")


def test_a_file_outside_the_areas_is_failed(stand_in_copy):
    (stand_in_copy / "scripts").mkdir()
    (stand_in_copy / "scripts" / "part.py").write_text("x = 1\n")
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", areas="failed")
    assert "scripts/part.py" in checked.line("areas")


def test_an_expected_failure_is_failed_and_named(stand_in_copy):
    mark = "import pytest\n\n\n@pytest.mark.xfail\n"
    write_test(stand_in_copy, mark + "def test_bad():\n    assert 1 == 2\n")
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", tests="failed")
    assert "test_bad" in checked.line("tests")


def test_a_skipped_test_is_couldnt_check_and_named(stand_in_copy):
    write_test(stand_in_copy, "import pytest\n\n\n@pytest.mark.skip\ndef test_bad():\n    pass\n")
    checked = Checked(stand_in_copy)
    checked.assert_answers(3, COULDNT, tests=COULDNT)
    assert "test_bad" in checked.line("tests")


def test_no_venv_is_couldnt_check(copy):
    shutil.rmtree(copy / ".venv")
    checked = Checked(copy)
    checked.assert_combined(3, COULDNT)
    assert "no .venv" in checked.lines[-1]
    assert not (copy / ".venv").exists()


@pytest.mark.parametrize(
    ("tool", "names"),
    [("ruff", ("lint", "format")), ("pyright", ("types",)), ("pytest", ("tests",))],
)
def test_a_missing_tool_is_couldnt_check(copy, tool, names):
    (copy / ".venv" / "bin" / tool).unlink()
    checked = Checked(copy)
    checked.assert_answers(3, COULDNT, **dict.fromkeys(names, COULDNT))
    for name in names:
        assert f"{tool} is missing" in checked.line(name)


@pytest.mark.parametrize(
    ("tool", "names"),
    [("ruff", ("lint", "format")), ("pyright", ("types",)), ("pytest", ("tests",))],
)
def test_a_tool_that_cannot_start_is_couldnt_check(copy, tool, names):
    path = copy / ".venv" / "bin" / tool
    # uv can hard-link a tool to its cache, so writing into the file would break every .venv.
    path.unlink()
    path.write_text("#!/no/such/interpreter\n")
    path.chmod(0o755)
    Checked(copy).assert_answers(3, COULDNT, **dict.fromkeys(names, COULDNT))


def test_a_file_that_pyright_passes_over_is_couldnt_check(copy):
    part = copy / "src/sds/verify/node_modules/part.py"
    part.parent.mkdir()
    part.write_text("x = 1\n")
    Checked(copy).assert_answers(3, COULDNT, types=COULDNT)


@pytest.mark.parametrize("force", ["", "force-exclude = true\n"])
def test_a_setting_cannot_leave_a_file_out_of_lint_or_format(stand_in_copy, force):
    settings = stand_in_copy / "pyproject.toml"
    excluded = '\nexclude = ["part.py"]\n'
    text = settings.read_text().replace("[tool.ruff]\n", f"[tool.ruff]\n{force}")
    text = text.replace("[tool.ruff.lint]\n", f"[tool.ruff.lint]{excluded}")
    settings.write_text(text + f"\n[tool.ruff.format]{excluded}")
    (stand_in_copy / "src/sds/verify/part.py").write_text("import os\nx = [1,2]\n")
    Checked(stand_in_copy).assert_answers(1, "failed", lint="failed", format="failed")


def test_zero_tests_collected_is_couldnt_check(stand_in_copy):
    shutil.rmtree(stand_in_copy / "tests")
    (stand_in_copy / "tests").mkdir()
    checked = Checked(stand_in_copy)
    checked.assert_answers(3, COULDNT, tests=COULDNT, **{"rule tests": COULDNT})
    assert "0 tests collected" in checked.line("tests")


def test_a_check_that_raises_an_error_is_couldnt_check(copy):
    # Ruff and Pyright pass over this directory. Five checks walk it, and can't read it.
    closed = copy / ".nox"
    closed.mkdir()
    closed.chmod(0)
    try:
        checked = Checked(copy)
    finally:
        closed.chmod(0o755)
    walk_it = ("suppressions", "areas", "words", "secrets", "exception text")
    checked.assert_answers(3, COULDNT, **dict.fromkeys(walk_it, COULDNT))
    for name in ("areas", "words"):
        assert "PermissionError" in checked.line(name)
    assert "git couldn't list every file" in checked.line("secrets")


def listed_word(use):
    """A listed word. It's looked up, because this file is examined and can't hold one."""
    return next(word.word for word in read_list(ROOT).words if word.use == use)


LISTED = listed_word("launch")
PART = "src/sds/verify/part.py"


@pytest.mark.parametrize(
    ("path", "text", "place"),
    [
        (PART, f"the_{LISTED}_count = 1\n", f"{PART}:1"),
        (PART, f"x = 1  # {LISTED.title()} it.\n", f"{PART}:1"),
        (PART, f'"""A part.\n\nIt {LISTED}es.\n"""\n', f"{PART}:3"),
        (PART, f'x = "a\\n{LISTED}"\n', f"{PART}:1"),
        (f"src/sds/verify/{LISTED}.py", "x = 1\n", f"the name src/sds/verify/{LISTED}.py"),
        (f"src/sds/verify/{LISTED}/part.py", "x = 1\n", f"the name src/sds/verify/{LISTED}"),
        ("docs/notes.md", f"# Notes\n\nThe {LISTED.upper()}.\n", "docs/notes.md:3"),
        ("src/sds/verify/part.unknown", f"{LISTED}\n", "src/sds/verify/part.unknown:1"),
    ],
    ids=["identifier", "comment", "docstring", "string", "file", "directory", "document", "other"],
)
def test_a_listed_word_is_failed_and_named(stand_in_copy, path, text, place):
    (stand_in_copy / path).parent.mkdir(parents=True, exist_ok=True)
    (stand_in_copy / path).write_text(text)
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", words="failed")
    assert f'{place} says "{LISTED}"; use: launch' in checked.line("words")


def test_a_word_that_only_holds_a_listed_one_is_passed(stand_in_copy):
    assert "release".endswith(listed_word("claim (its expiry)"))
    (stand_in_copy / "docs" / "notes.md").write_text("Release and releases\n")
    Checked(stand_in_copy).assert_answers(0, "passed")


def write_exception(stand_in_copy, file, phrase):
    entry = f'\n[[exception]]\nfile = "{file}"\nphrase = "{phrase}"\nreason = "a proof"\n'
    with (stand_in_copy / EXCEPTIONS).open("a") as exceptions:
        exceptions.write(entry)


def test_an_exception_excuses_its_phrase(stand_in_copy):
    (stand_in_copy / "docs" / "notes.md").write_text(f"Set `{LISTED} = 1`.\n")
    write_exception(stand_in_copy, "docs/notes.md", f"{LISTED} = 1")
    Checked(stand_in_copy).assert_answers(0, "passed")


def test_a_dead_exception_is_failed(stand_in_copy):
    write_exception(stand_in_copy, "docs/notes.md", f"{LISTED} = 1")
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", words="failed")
    assert "the exception for docs/notes.md excuses nothing" in checked.line("words")


MIGRATION = "src/sds/record/schema/versions/0099_a_proof.py"
ASSIGNED = listed_word("proposal version")


def test_a_migrations_assigned_names_need_no_new_exception(stand_in_copy):
    path = stand_in_copy / MIGRATION
    path.write_text(f'"""A proof."""\n\n{ASSIGNED} = "x"\ndown_{ASSIGNED} = "y"\n')
    Checked(stand_in_copy).assert_answers(0, "passed")
    with path.open("a") as migration:
        migration.write(f"# The {ASSIGNED}.\n")
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", words="failed")
    assert f'{MIGRATION}:5 says "{ASSIGNED}"' in checked.line("words")


@pytest.mark.parametrize("text", [None, "", '{"words": []}\n'])
def test_a_missing_or_empty_list_of_words_is_couldnt_check(stand_in_copy, text):
    (stand_in_copy / LIST).unlink()
    if text is not None:
        (stand_in_copy / LIST).write_text(text)
    checked = Checked(stand_in_copy)
    # The tests fail too, because one of them reads the list.
    checked.assert_answers(1, "failed", words=COULDNT, tests="failed")
    assert LIST.name in checked.line("words")


def test_a_file_that_cant_be_opened_is_couldnt_check(stand_in_copy):
    path = stand_in_copy / "docs" / "notes.md"
    path.write_text("a\n")
    path.chmod(0)
    checked = Checked(stand_in_copy)
    checked.assert_answers(3, COULDNT, words=COULDNT, secrets=COULDNT)
    for name in ("words", "secrets"):
        assert "docs/notes.md" in checked.line(name)


def test_a_file_that_isnt_text_is_couldnt_check(stand_in_copy):
    (stand_in_copy / "docs" / "notes.md").write_bytes(b"\xff")
    Checked(stand_in_copy).assert_answers(3, COULDNT, words=COULDNT)


# Joined when the proof runs, so that this file holds no secret's shape.
GITHUB_TOKEN = "gh" + "p_" + "a1" * 18


def test_a_secret_shape_in_a_file_is_failed_and_named(stand_in_copy):
    (stand_in_copy / "docs" / "notes.md").write_text(f"{GITHUB_TOKEN}\n")
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", secrets="failed")
    assert "docs/notes.md holds a secret's shape: GitHub token" in checked.line("secrets")
    assert GITHUB_TOKEN not in "\n".join(checked.lines)


def test_a_secret_shape_in_the_history_is_failed_and_names_the_commit(stand_in_copy):
    (stand_in_copy / "docs" / "notes.md").write_text(f"{GITHUB_TOKEN}\n")
    added = commit_all(stand_in_copy, "Add notes.")
    (stand_in_copy / "docs" / "notes.md").unlink()
    commit_all(stand_in_copy, "Take the notes out.")
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", secrets="failed")
    finding = f"docs/notes.md in commit {added[:12]} holds a secret's shape: GitHub token"
    assert finding in checked.line("secrets")
    assert GITHUB_TOKEN not in "\n".join(checked.lines)


def test_a_secret_files_pattern_left_out_of_gitignore_is_failed_and_named(stand_in_copy):
    ignored = stand_in_copy / ".gitignore"
    ignored.write_text(ignored.read_text().replace("*.key\n", ""))
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", **{"secret files": "failed"})
    assert "*.key isn't ignored: x.key, x/x.key" in checked.line("secret files")


@pytest.mark.parametrize("runner", ["raise RuntimeError\n", "", "import sys\n\nsys.exit(0)\n"])
def test_a_runner_that_stops_is_couldnt_check(copy, runner):
    (copy / "src/sds/checks/own_checks.py").write_text(runner)
    checked = Checked(copy)
    checked.assert_combined(3, COULDNT)
    assert "the runner stopped with exit code" in checked.lines[-1]


@pytest.mark.parametrize("option", [f"--ignore={FILTERED}", "-k combine"])
def test_a_filter_from_the_caller_is_couldnt_check(stand_in_copy, option):
    checked = Checked(stand_in_copy, PYTEST_ADDOPTS=option)
    checked.assert_answers(3, COULDNT, tests=COULDNT)


def test_a_venv_from_another_checkout_is_couldnt_check(copy):
    shutil.rmtree(copy / ".venv")
    (copy / ".venv").symlink_to(ROOT / ".venv")
    Checked(copy).assert_answers(3, COULDNT, **dict.fromkeys(NAMES, COULDNT))


def test_making_a_copy_leaves_the_worktree_unchanged(tmp_path):
    def state():
        index = Path(must("git", "rev-parse", "--git-path", "index", cwd=ROOT))
        status = run("git", "--no-optional-locks", "status", "--porcelain", "--ignored", cwd=ROOT)
        assert status.returncode == 0, status.stderr
        return status.stdout, (ROOT / index).read_bytes()

    before = state()
    archive_tree(tmp_path)
    assert state() == before


def test_a_copy_leaves_out_only_the_proofs(archive):
    in_copy = set(must("tar", "-t", "-f", str(archive), cwd=ROOT).splitlines())
    listed = must("git", "ls-files", "--cached", "--others", "--exclude-standard", cwd=ROOT)
    on_disk = {path for path in listed.splitlines() if (ROOT / path).exists()}
    assert on_disk - in_copy == {LEFT_OUT.as_posix()}


def test_a_cut_down_copy_leaves_out_only_the_areas_tests(archive, cut_archive):
    whole = files_in_archive(archive)
    tests = {path for path in whole if is_in_an_areas_tests(path)}
    left_out = whole - files_in_archive(cut_archive)
    assert left_out
    assert left_out <= tests
    kept = {path for path in tests - left_out if is_a_test_file(path)}
    assert KEPT <= kept <= named_by_the_lists() | KEPT


def test_a_cut_down_copy_keeps_a_file_that_a_list_names_and_its_areas_other_files(
    archive, tmp_path
):
    whole = files_in_archive(archive)
    named = min(p for p in whole if is_in_an_areas_tests(p) and p.match("test_*.py"))
    area = {p for p in whole if p.parts[:2] == named.parts[:2]}
    assert [p for p in area if p != named and is_a_test_file(p)]
    kept = files_in_archive(cut_down(archive, {named}, tmp_path / "cut.tar"))
    in_tests = {path for path in kept if is_in_an_areas_tests(path)}
    assert in_tests >= {named} | {p for p in area if not is_a_test_file(p)}
    assert [p for p in in_tests if is_a_test_file(p)] == [named]


def test_a_cut_down_copy_keeps_what_a_kept_file_imports_and_each_conftest_above_it():
    texts = {
        PurePosixPath(name): text
        for name, text in {
            "tests/a/test_x.py": b"from tests.b.inner.conftest import helper\n",
            "tests/a/conftest.py": b"from tests.b.test_y import thing\n",
            "tests/b/inner/conftest.py": b"from tests.c.conftest import shared\n",
            "tests/b/conftest.py": b"",
            "tests/b/test_y.py": b"",
            "tests/c/conftest.py": b"",
            "tests/c/deeper/conftest.py": b"",
            "tests/d/conftest.py": b"",
        }.items()
    }

    kept = kept_in_the_tests(texts, {PurePosixPath("tests/a/test_x.py")})

    assert {path.as_posix() for path in kept} == {
        "tests/a/test_x.py",
        "tests/a/conftest.py",
        "tests/b/inner/conftest.py",
        "tests/b/conftest.py",
        "tests/c/conftest.py",
    }


# A rule's test that can't pass yet (D-92). The proofs put it in another area of the copy.
RULE_FILE = "tests/verify/test_rule_5.py"
RULE_TEST = f"{RULE_FILE}::test_rule_5_bad"
FINDING = 'finding = "ORCH-070"'
FAILS = "def test_rule_5_bad():\n    assert 1 == 2\n"
PASSES = "def test_rule_5_bad():\n    pass\n"
XFAIL = "import pytest\n\n\n@pytest.mark.xfail\n"
BROKEN_FIXTURE = "import pytest\n\n\n@pytest.fixture\ndef broken():\n    yield\n    1 / 0\n\n\n"


def write_rule_test(copy, text, file=RULE_FILE):
    path = copy / file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def entry(test=RULE_TEST, fix=FINDING):
    assert test not in ALREADY, f"{test} is already on the list"
    return f'\n[[failure]]\ntest = "{test}"\n{fix}\n'


def write_list(copy, test=RULE_TEST, fix=FINDING):
    with (copy / RECORDED).open("a") as recorded:
        recorded.write(entry(test, fix))


def recorded_tests(checked):
    """The tests that the recorded failures' lines name."""
    count = int(checked.line("recorded failures").removesuffix(" failed"))
    at = checked.lines.index(f"recorded failures: {count} failed")
    return [line.strip().split(": fixed by ")[0] for line in checked.lines[at + 1 : at + 1 + count]]


def counts(checked):
    match = re.match(r"passed \((\d+) tests collected, (\d+) passed", checked.line("tests"))
    assert match, checked.line("tests")
    return int(match[1]), int(match[2])


@pytest.mark.parametrize(
    ("fix", "named"),
    [(FINDING, "finding ORCH-070"), ('step = 4\narea = "Verify"', "step 4, at Verify")],
)
def test_a_listed_rule_test_that_fails_in_its_call_is_a_recorded_failure(stand_in_copy, fix, named):
    write_rule_test(stand_in_copy, FAILS)
    write_list(stand_in_copy, fix=fix)
    checked = Checked(stand_in_copy)
    checked.assert_answers(0, "passed")
    collected, passed = counts(checked)
    assert passed == collected - len(ALREADY) - 1
    at = checked.lines.index(f"recorded failures: {len(ALREADY) + 1} failed")
    assert f"  {RULE_TEST}: fixed by {named}" in checked.lines[at + 1 : at + 2 + len(ALREADY)]


def test_a_listed_rule_test_below_its_area_is_judged_as_one_at_its_top(stand_in_copy):
    nested = RULE_FILE.replace("/verify/", "/verify/deeper/")
    write_rule_test(stand_in_copy, FAILS, nested)
    write_list(stand_in_copy, RULE_TEST.replace(RULE_FILE, nested))
    checked = Checked(stand_in_copy)
    checked.assert_answers(0, "passed")
    assert f"{nested}::test_rule_5_bad" in recorded_tests(checked)


def test_an_unlisted_failing_rule_test_is_failed(stand_in_copy):
    write_rule_test(stand_in_copy, FAILS)
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", tests="failed")
    assert f"{RULE_TEST} failed" in checked.line("tests")
    assert checked.line("recorded failures") == f"{len(ALREADY)} failed"


@pytest.mark.parametrize(
    ("text", "answer", "reason"),
    [
        (PASSES, "failed", "passed; take it off src/sds/checks/recorded_failures.toml"),
        ("def test_rule_5_other():\n    pass\n", COULDNT, "wasn't collected"),
        ('raise RuntimeError("not collected")\n\n\n' + FAILS, COULDNT, "wasn't collected"),
        (XFAIL.replace("xfail", "skip") + FAILS, COULDNT, "was skipped"),
        (XFAIL + FAILS, "failed", "is marked as an expected failure"),
        (XFAIL.replace("xfail", "xfail(strict=True)") + PASSES, "failed", "is marked as an"),
        (
            BROKEN_FIXTURE.replace("    yield\n", "") + FAILS.replace("bad()", "bad(broken)"),
            COULDNT,
            "had an error in setup",
        ),
        (BROKEN_FIXTURE + PASSES.replace("bad()", "bad(broken)"), COULDNT, "error in teardown"),
        (BROKEN_FIXTURE + FAILS.replace("bad()", "bad(broken)"), COULDNT, "error in teardown"),
    ],
    ids=[
        "passes",
        "not collected",
        "collection error",
        "skipped",
        "expected failure",
        "strict expected failure that passes",
        "setup error",
        "teardown error",
        "failure and teardown error",
    ],
)
def test_a_listed_rule_test_that_isnt_a_clean_failure_blocks(stand_in_copy, text, answer, reason):
    write_rule_test(stand_in_copy, text)
    write_list(stand_in_copy)
    checked = Checked(stand_in_copy)
    checked.assert_answers(1 if answer == "failed" else 3, answer, tests=answer)
    # A collection error's traceback runs onto the lines after the tests line.
    output = "\n".join(checked.lines)
    assert f"{RULE_TEST} " in output
    assert reason in output
    # Only the list's real entries are recorded. A collection error leaves none to count.
    assert set(recorded_tests(checked)) <= set(ALREADY)


@pytest.mark.parametrize(
    ("text", "reason"),
    [(None, "can't be read"), ("[[failure]\n", "isn't a list of recorded failures")],
)
def test_a_missing_or_unreadable_list_is_couldnt_check_and_counts_nothing(
    stand_in_copy, text, reason
):
    (stand_in_copy / RECORDED).unlink()
    if text is not None:
        (stand_in_copy / RECORDED).write_text(text)
    checked = Checked(stand_in_copy)
    checked.assert_answers(3, COULDNT, tests=COULDNT)
    assert reason in checked.line("tests")
    assert not [line for line in checked.lines if line.startswith("recorded failures")]


@pytest.mark.parametrize(
    "test",
    [RULE_FILE, "tests/verify/test_part.py::test_part_bad", "tests/verify/test_rule_5.py::test_*"],
    ids=["a whole file", "not a rule's test", "a pattern"],
)
def test_an_entry_for_anything_but_one_rule_test_is_refused(stand_in_copy, test):
    write_rule_test(stand_in_copy, FAILS)
    (stand_in_copy / "tests/verify/test_part.py").write_text(
        "def test_part_bad():\n    assert 1 == 2\n"
    )
    write_list(stand_in_copy, test)
    checked = Checked(stand_in_copy)
    checked.assert_answers(3, COULDNT, tests=COULDNT)
    assert f"{test} isn't one rule's test" in checked.line("tests")


def test_a_filter_that_leaves_out_a_listed_test_is_couldnt_check(stand_in_copy):
    write_rule_test(stand_in_copy, FAILS)
    write_list(stand_in_copy)
    checked = Checked(stand_in_copy, PYTEST_ADDOPTS=f"--deselect {RULE_TEST}")
    checked.assert_answers(3, COULDNT, tests=COULDNT)
    assert f"{RULE_TEST} was collected and didn't run" in checked.line("tests")


# Nothing but the list excuses a failure: not a marker, a hook, a setting, or a variable.


def test_a_setting_cannot_turn_a_marked_test_into_a_recorded_failure(stand_in_copy):
    settings = stand_in_copy / "pyproject.toml"
    settings.write_text(
        settings.read_text().replace('"--strict-markers"', '"--strict-markers", "--runxfail"')
    )
    write_rule_test(stand_in_copy, XFAIL + FAILS)
    write_list(stand_in_copy)
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", tests="failed")
    assert "is marked as an expected failure" in checked.line("tests")


def test_a_variable_cannot_turn_a_marked_test_into_a_recorded_failure(stand_in_copy):
    write_rule_test(stand_in_copy, XFAIL + FAILS)
    write_list(stand_in_copy)
    checked = Checked(stand_in_copy, PYTEST_ADDOPTS="--runxfail")
    checked.assert_answers(1, "failed", tests="failed")
    assert "is marked as an expected failure" in checked.line("tests")


def test_a_hook_cannot_pass_a_failure_off_as_a_listed_one(stand_in_copy):
    write_rule_test(stand_in_copy, FAILS.replace("_bad", "_other"))
    hook = f'def pytest_runtest_logreport(report):\n    report.nodeid = "{RULE_TEST}"\n'
    (stand_in_copy / "tests/verify/conftest.py").write_text(hook)
    write_list(stand_in_copy)
    checked = Checked(stand_in_copy)
    checked.assert_answers(3, COULDNT, tests=COULDNT)
    assert f"{RULE_TEST} is on" in checked.line("tests")
    assert checked.line("recorded failures") == f"{len(ALREADY)} failed"


def test_a_list_anywhere_else_excuses_nothing(stand_in_copy):
    write_rule_test(stand_in_copy, FAILS)
    (stand_in_copy / "tests/verify/recorded_failures.toml").write_text(entry())
    checked = Checked(stand_in_copy)
    checked.assert_answers(1, "failed", tests="failed")
    assert f"{RULE_TEST} failed" in checked.line("tests")
