"""The generated copy of the model's table, and the command that writes it."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.checks.word_list import LIST, Word, WordList, read_list, render
from sds.checks.word_list_generator import ModelError, main, read_table

ROOT = Path(__file__).parents[2]
TABLE = """# A model

| Word | Meaning |
|---|---|
| flam | Not this table |

Don't use these words:

| Word | Use this |
|---|---|
| flim | flam |
| blue teapot, semi-flim | kettle; its history is a pot |
| snark (a boojum) | quark (its colour) |

### Another heading

| Word | Meaning |
|---|---|
| zed | Not this table |
"""
WORDS = (
    Word("flim", "", "flam"),
    Word("blue teapot", "", "kettle; its history is a pot"),
    Word("semi-flim", "", "kettle; its history is a pot"),
    Word("snark", "a boojum", "quark (its colour)"),
)


def a_list():
    return WordList("a" * 64, "b" * 40, WORDS)


def written(tmp_path, text):
    path = tmp_path / LIST
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return tmp_path


def test_this_repositorys_list_is_what_the_generator_gives():
    assert render(read_list(ROOT)) == (ROOT / LIST).read_text()


def test_a_list_reads_back_as_it_was(tmp_path):
    assert read_list(written(tmp_path, render(a_list()))) == a_list()


def test_a_missing_list_cant_be_read(tmp_path):
    with pytest.raises(CouldntCheckError, match="word_list.json"):
        read_list(tmp_path)


def test_a_list_that_cant_be_opened_cant_be_read(tmp_path):
    path = written(tmp_path, render(a_list())) / LIST
    path.chmod(0)
    with pytest.raises(CouldntCheckError, match="word_list.json"):
        read_list(tmp_path)


def edited(**changes):
    contents = json.loads(render(a_list())) | changes
    return json.dumps(contents, indent=2) + "\n"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{}",
        "[]",
        "not JSON",
        edited(words=[]),
        edited(words=json.loads(render(a_list()))["words"][1:]),
        edited(words=[{"word": "flim", "sense": "", "use": 3}]),
        edited(model_sha256="abc"),
        edited(model_sha256=3),
        edited(sds_hq_commit="abc"),
        edited(extra=""),
        render(a_list()) + "\n",
        render(a_list()).replace('"flam"', '"other"'),
        render(WordList("abc", "b" * 40, WORDS)),
        render(WordList("a" * 64, "abc", WORDS)),
        render(WordList("a" * 64, "b" * 40, ())),
        render(WordList("a" * 64, "b" * 40, (Word("flim", "", ""),))),
        render(WordList("a" * 64, "b" * 40, (Word("the", "", "a"),))),
    ],
)
def test_a_list_that_the_generator_didnt_write_cant_be_read(tmp_path, text):
    with pytest.raises(CouldntCheckError, match="word_list.json"):
        read_list(written(tmp_path, text))


def test_the_table_is_read():
    assert read_table(TABLE) == WORDS


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Don't use these words:", "Avoid these:"),
        ("# A model", "Don't use these words:"),
        ("| Word | Use this |", "| Word | Instead |"),
        ("|---|---|\n| flim", "| flim"),
        ("| flim | flam |", "| flim |"),
        ("| flim | flam |", "| flim | flam | more |"),
        ("| flim | flam |", "|  | flam |"),
        ("| flim | flam |", "| flim |  |"),
        ("| flim | flam |", "| flim, | flam |"),
        ("| flim | flam |", "| flim/flum | flam |"),
        ("| flim | flam |", "| `flim` | flam |"),
        ("| flim | flam |", "| flim (a, b) | flam |"),
        ("| flim | flam |", "| (a) | flam |"),
        ("| flim | flam |", "| flim () | flam |"),
        ("| flim | flam |", "| flim2 | flam |"),
        ("| flim | flam |", "| fl\\|im | flam |"),
        ("| flim | flam |", "| the | flam |"),
        ("| flim | flam |", "flim | flam"),
        ("| flim | flam |", "| flim | flam |\n\n"),
        ("| flim | flam |", "| flim | flam |\n| Flim | flum |"),
        ("| flim | flam |", "| flim | flam |\n| semi flim | flum |"),
        ("### Another", "more | text\n\n### Another"),
    ],
)
def test_a_table_it_cant_parse_is_refused(old, new):
    changed = TABLE.replace(old, new, 1)
    assert changed != TABLE
    with pytest.raises(ModelError):
        read_table(changed)


@pytest.mark.parametrize("end", ["", "\n### Another heading\n"])
def test_a_table_with_no_rows_is_refused(end):
    with pytest.raises(ModelError, match="no rows"):
        read_table(TABLE.split("| flim")[0] + end)


def git(repository, *arguments):
    identity = ("-c", "user.name=A", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false")
    command = ["git", "-C", str(repository), *identity, *arguments]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def model(tmp_path, monkeypatch):
    """A committed model, and this process in a tree that has a place for the list."""
    path = tmp_path / "hq" / "plan" / "model.md"
    path.parent.mkdir(parents=True)
    path.write_text(TABLE)
    git(tmp_path, "init", "--quiet", "hq")
    git(tmp_path / "hq", "add", ".")
    git(tmp_path / "hq", "commit", "--quiet", "-m", "a")
    tree = tmp_path / "tree"
    (tree / LIST).parent.mkdir(parents=True)
    monkeypatch.chdir(tree)
    return path


def test_the_command_writes_the_list(model):
    main([str(model)])
    commit = git(model.parent, "rev-parse", "HEAD")
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    assert read_list(Path.cwd()) == WordList(digest, commit, WORDS)
    assert str(model.parent) not in Path(LIST).read_text()


def test_the_commit_is_the_one_that_last_changed_the_model(model):
    commit = git(model.parent, "rev-parse", "HEAD")
    git(model.parent, "commit", "--quiet", "--allow-empty", "-m", "b")
    main([str(model)])
    assert read_list(Path.cwd()).sds_hq_commit == commit


def test_a_model_that_differs_from_its_commit_is_refused(model):
    model.write_text(TABLE.replace("| flim |", "| flum |"))
    with pytest.raises(ModelError, match="commit"):
        main([str(model)])
    assert not Path(LIST).exists()


def test_a_model_that_isnt_committed_is_refused(model):
    other = model.with_name("other.md")
    other.write_text(TABLE)
    with pytest.raises(ModelError, match="commit"):
        main([str(other)])


def test_a_refused_table_leaves_the_list_as_it_was(model):
    Path(LIST).write_text("before")
    model.write_text("# No table\n")
    git(model.parent, "commit", "--quiet", "-am", "b")
    with pytest.raises(ModelError):
        main([str(model)])
    assert Path(LIST).read_text() == "before"


def test_a_model_that_isnt_text_is_refused(model):
    model.write_bytes(b"\xff")
    git(model.parent, "commit", "--quiet", "-am", "b")
    with pytest.raises(ModelError, match="can't be read"):
        main([str(model)])


@pytest.mark.parametrize("arguments", [[], ["no/such/model.md"], ["a", "b"]])
def test_a_command_without_one_model_is_refused(model, arguments):
    with pytest.raises(ModelError):
        main(arguments)
