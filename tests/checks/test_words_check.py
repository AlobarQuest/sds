"""Every word here is made up, so that this file holds no listed word."""

import json
import os
from pathlib import Path

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.checks.word_exceptions import EXCEPTIONS, read_assigned_names
from sds.checks.word_list import LIST, Word, WordList, read_list, render
from sds.checks.words_check import check_words
from sds.record.migrate import VERSIONS

WORDS = (Word("flim", "", "flam"), Word("snark", "a boojum", "quark"))


@pytest.fixture
def tree(tmp_path):
    write(tmp_path, LIST, render(WordList("a" * 64, "b" * 40, WORDS)))
    write(tmp_path, EXCEPTIONS, "")
    write(tmp_path, "README.md", "Nothing to see.\n")
    return tmp_path


def write(tree, path, text):
    (tree / path).parent.mkdir(parents=True, exist_ok=True)
    (tree / path).write_text(text)


def entry(file, phrase, reason="a tool requires it"):
    values = {"file": file, "phrase": phrase, "reason": reason}
    lines = [f"{key} = {json.dumps(value)}" for key, value in values.items()]
    return "\n".join(["[[exception]]", *lines, ""])


def result(tree):
    return run_check("words", lambda: check_words(tree))


def test_a_tree_with_no_listed_word_is_passed(tree):
    assert str(result(tree)) == "words: passed (1 files)"


@pytest.mark.parametrize(
    "path",
    ["part.py", "README.md", "Makefile", "part.unknown", "no_suffix", ".hidden", "a/part.csv"],
)
def test_a_word_in_any_kind_of_file_is_failed(tree, path):
    write(tree, path, "one\ntwo flims\n")
    assert result(tree).answer is Answer.FAILED
    assert f'{path}:2 says "flim"; use: flam' in result(tree).reason


def test_the_sense_is_given(tree):
    write(tree, "part.py", "snark = 1\n")
    assert 'says "snark" (a boojum); use: quark' in result(tree).reason


@pytest.mark.parametrize(
    ("directory", "files"),
    [("flim.py", []), ("deep/my_flim", ["a.py", "b.py"]), ("deep/Flims", ["a/a.md", "a/b.md"])],
)
def test_a_word_in_a_name_is_failed_once(tree, directory, files):
    for path in [f"{directory}/{file}" for file in files] or [directory]:
        write(tree, path, "x = 1\n")
    assert f'the name {directory} says "flim"' in result(tree).reason
    assert result(tree).reason.count(" says ") == 1


def test_every_word_on_every_line_is_named(tree):
    write(tree, "part.py", "flim\nsnark flim\n")
    assert result(tree).reason.count(" says ") == 3


def test_a_link_is_examined_as_the_text_it_holds(tree):
    os.symlink("no/such/flim", tree / "linked")
    assert 'linked:1 says "flim"' in result(tree).reason


@pytest.mark.parametrize("data", [b"\xff\xfe", "a".encode("utf-16-le")])
def test_a_file_that_isnt_text_is_couldnt_check(tree, data):
    (tree / "part.bin").write_bytes(data)
    assert result(tree).answer is Answer.COULDNT_CHECK
    assert "part.bin" in result(tree).reason


def test_a_file_that_cant_be_opened_is_couldnt_check(tree):
    (tree / "README.md").chmod(0)
    assert result(tree).answer is Answer.COULDNT_CHECK
    assert "README.md" in result(tree).reason


def test_what_isnt_a_file_is_couldnt_check(tree):
    os.mkfifo(tree / "pipe")
    assert result(tree).answer is Answer.COULDNT_CHECK
    assert "pipe" in result(tree).reason


def test_a_word_is_failed_though_another_file_cant_be_read(tree):
    (tree / "part.bin").write_bytes(b"\xff")
    write(tree, "part.py", "flim\n")
    assert result(tree).answer is Answer.FAILED


def test_examining_nothing_is_couldnt_check(tree):
    (tree / "README.md").unlink()
    assert result(tree).answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize("path", [LIST, EXCEPTIONS])
def test_a_missing_list_is_couldnt_check(tree, path):
    (tree / path).unlink()
    assert result(tree).answer is Answer.COULDNT_CHECK
    assert path.name in result(tree).reason


@pytest.mark.parametrize(
    "path", ["uv.lock", "docs/superpowers/reports/flim.md", "docs/superpowers/reports/a/b.md"]
)
def test_what_is_left_out(tree, path):
    write(tree, path, "flim\n")
    assert result(tree).answer is Answer.PASSED


@pytest.mark.parametrize(
    "path",
    [
        "deep/uv.lock",
        "docs/superpowers/reports.md",
        "docs/superpowers/other/a.md",
        "src/docs/superpowers/reports/a.md",
        f"deep/{LIST.name}",
    ],
)
def test_nothing_else_is_left_out(tree, path):
    write(tree, path, "flim\n")
    assert result(tree).answer is Answer.FAILED


def test_an_exception_excuses_its_phrase_in_its_file(tree):
    write(tree, "part.py", "import flim\n")
    write(tree, EXCEPTIONS, entry("part.py", "import flim"))
    assert result(tree).answer is Answer.PASSED


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("part.py", "import flim\nflim()\n"),
        ("part.py", "import flims\n"),
        ("part.py", "import flim2\n"),
        ("part.py", "reimport flim\n"),
        ("part.py", "import  flim\n"),
        ("part.py", "Import flim\n"),
        ("other.py", "import flim\n"),
        ("deep/part.py", "import flim\n"),
    ],
)
def test_an_exception_excuses_nothing_else(tree, path, text):
    write(tree, path, text)
    write(tree, EXCEPTIONS, entry("part.py", "import flim"))
    assert f"{path}:" in result(tree).reason


def test_an_exception_can_excuse_a_name_but_not_its_contents(tree):
    write(tree, "deep/flim.toml", "x = 1\n")
    write(tree, EXCEPTIONS, entry("deep/flim.toml", "flim.toml"))
    assert result(tree).answer is Answer.PASSED
    write(tree, "deep/flim.toml", "flim = 1\n")
    assert result(tree).answer is Answer.FAILED


def test_an_exception_for_a_directorys_name_doesnt_cover_what_it_holds(tree):
    write(tree, "flim.d/part.py", "x = 1\n")
    write(tree, EXCEPTIONS, entry("flim.d", "flim.d"))
    assert result(tree).answer is Answer.PASSED
    write(tree, "flim.d/part.py", "flim.d = 1\n")
    assert result(tree).answer is Answer.FAILED


@pytest.mark.parametrize("file", ["part.py", "no_such.py", "uv.lock", "./other.py", "deep", "*.py"])
def test_an_exception_that_matches_nothing_is_failed(tree, file):
    write(tree, "part.py", "x = 1\n")
    write(tree, "uv.lock", "import flim\n")
    write(tree, "deep/part.py", "x = 1\n")
    write(tree, EXCEPTIONS, entry(file, "import flim"))
    assert result(tree).answer is Answer.FAILED
    assert f"the exception for {file}" in result(tree).reason


def test_a_phrase_with_no_listed_word_is_failed(tree):
    write(tree, "part.py", "import other\n")
    write(tree, EXCEPTIONS, entry("part.py", "import other"))
    assert "the exception for part.py" in result(tree).reason


def test_a_second_exception_for_the_same_place_is_failed(tree):
    write(tree, "part.py", "import flim\n")
    write(tree, EXCEPTIONS, entry("part.py", "import flim") * 2)
    assert result(tree).answer is Answer.FAILED


def test_an_exception_for_a_file_that_cant_be_read_is_couldnt_check(tree):
    (tree / "part.py").write_bytes(b"import flim\xff")
    write(tree, EXCEPTIONS, entry("part.py", "import flim"))
    assert result(tree).answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize("phrase", ["flim", "Flims", " flim ", '"flim"', "_flim_"])
def test_an_exception_for_the_bare_word_is_refused(tree, phrase):
    write(tree, "part.py", f"x = {phrase}\n")
    write(tree, EXCEPTIONS, entry("part.py", phrase))
    assert result(tree).answer is Answer.FAILED
    assert "the exception for part.py" in result(tree).reason


def test_a_phrase_with_overlapping_listed_phrases_isnt_bare(tree):
    phrases = (Word("blue teapot", "", "kettle"), Word("teapot lid", "", "cover"))
    write(tree, LIST, render(WordList("a" * 64, "b" * 40, phrases)))
    write(tree, "part.py", "blue teapot lid: x\n")
    write(tree, EXCEPTIONS, entry("part.py", "blue teapot lid: x"))
    assert result(tree).answer is Answer.PASSED
    write(tree, EXCEPTIONS, entry("part.py", "blue teapot lid"))
    assert "has to hold more than the word" in result(tree).reason


@pytest.mark.parametrize(
    "text",
    [
        "not TOML",
        "other = 1\n",
        "exception = 3\n",
        "exception = [3]\n",
        '[[exception]]\nfile = "a"\nphrase = "import flim"\n',
        entry("a", "import flim") + 'more = "b"\n',
        entry("a", "import flim").replace('"a"', "3"),
        entry("", "import flim"),
        entry("a", ""),
        entry("a", "import flim", reason=" "),
        entry("a", "import\nflim"),
    ],
)
def test_an_exceptions_list_it_cant_use_is_couldnt_check(tree, text):
    write(tree, EXCEPTIONS, text)
    assert result(tree).answer is Answer.COULDNT_CHECK
    assert EXCEPTIONS.name in result(tree).reason


@pytest.mark.parametrize("extra", ["# flim\n", 'reason = "flim"'])
def test_the_exceptions_list_is_examined_beyond_its_phrases(tree, extra):
    write(tree, "part.py", 'import "flim"\n')
    text = entry("part.py", 'import "flim"')
    write(tree, EXCEPTIONS, text)
    assert result(tree).answer is Answer.PASSED
    reason = 'reason = "a tool requires it"'
    changed = text.replace(reason, extra) if extra.startswith("reason") else text + extra
    write(tree, EXCEPTIONS, changed)
    assert f"{EXCEPTIONS.as_posix()}:" in result(tree).reason


def assigned(folder, name, reason="a tool requires it"):
    values = {"folder": folder, "name": name, "reason": reason}
    lines = [f"{key} = {json.dumps(value)}" for key, value in values.items()]
    return "\n".join(["[[assigned_name]]", *lines, ""])


@pytest.mark.parametrize(
    "text", ["flim = 1\n", "flim=1\n", "flim \t = 1\n", "x = 1\nflim = (\n    1\n)\n"]
)
def test_an_assigned_name_excuses_the_name_where_it_is_assigned(tree, text):
    write(tree, "mig/a.py", text)
    write(tree, "mig/b.py", "down_flim = None\nflim = 2\n")
    write(tree, EXCEPTIONS, assigned("mig", "flim") + assigned("mig", "down_flim"))
    assert result(tree).answer is Answer.PASSED


@pytest.mark.parametrize(
    ("path", "text", "place"),
    [
        ("mig/b.py", "# flim\n", "mig/b.py:1"),
        ("mig/b.py", '"""The flim."""\n', "mig/b.py:1"),
        ("mig/b.py", "x = 'flim'\n", "mig/b.py:1"),
        ("mig/b.py", 'flim = "flim"\n', "mig/b.py:1"),
        ("mig/b.py", "if x:\n    flim = 1\n", "mig/b.py:2"),
        ("mig/b.py", "flims = 1\n", "mig/b.py:1"),
        ("mig/b.py", "flim_x = 1\n", "mig/b.py:1"),
        ("mig/b.py", "Flim = 1\n", "mig/b.py:1"),
        ("mig/b.py", "flim == 1\n", "mig/b.py:1"),
        ("mig/b.py", "flim\n= 1\n", "mig/b.py:1"),
        ("mig/b.py", "flim: str = 1\n", "mig/b.py:1"),
        ("mig/b.py", "x = 1; flim = 1\n", "mig/b.py:1"),
        ("mig/b.py", "x.flim = 1\n", "mig/b.py:1"),
        ("mig/deep/b.py", "flim = 1\n", "mig/deep/b.py:1"),
        ("other/b.py", "flim = 1\n", "other/b.py:1"),
        ("b.py", "flim = 1\n", "b.py:1"),
        ("mig/flim.py", "x = 1\n", "the name mig/flim.py"),
    ],
)
def test_an_assigned_name_excuses_nothing_else(tree, path, text, place):
    write(tree, "mig/a.py", "flim = 1\n")
    write(tree, path, text)
    write(tree, EXCEPTIONS, assigned("mig", "flim"))
    assert f'{place} says "flim"' in result(tree).reason
    assert result(tree).reason.count(" says ") == 1


def test_an_assigned_name_comes_before_a_phrase(tree):
    write(tree, "mig/a.py", "flim = 1\n")
    write(tree, EXCEPTIONS, entry("mig/a.py", "flim = 1") + assigned("mig", "flim"))
    assert result(tree).answer is Answer.FAILED
    assert "the exception for mig/a.py excuses nothing" in result(tree).reason


@pytest.mark.parametrize(
    ("folder", "path", "text"),
    [
        ("no_such", "mig/a.py", "x = 1\n"),
        ("mig", "mig/a.py", "x = 1\n"),
        ("mig", "mig/deep/a.py", "x = 1\n"),
        ("mig/", "mig/a.py", "flim = 1\n"),
        ("./mig", "mig/a.py", "flim = 1\n"),
    ],
)
def test_an_assigned_name_that_excuses_nothing_is_failed(tree, folder, path, text):
    write(tree, path, text)
    write(tree, EXCEPTIONS, assigned(folder, "flim"))
    assert result(tree).answer is Answer.FAILED
    assert f"the exception for the name flim in {folder} excuses nothing" in result(tree).reason


def test_an_assigned_name_for_an_empty_folder_is_failed(tree):
    (tree / "mig").mkdir()
    write(tree, EXCEPTIONS, assigned("mig", "flim"))
    assert "the exception for the name flim in mig excuses nothing" in result(tree).reason


def test_a_second_assigned_name_for_the_same_place_is_failed(tree):
    write(tree, "mig/a.py", "flim = 1\n")
    write(tree, EXCEPTIONS, assigned("mig", "flim") * 2)
    assert result(tree).answer is Answer.FAILED
    assert "the exception for the name flim in mig excuses nothing" in result(tree).reason


def test_an_assigned_name_for_a_folder_with_a_file_that_cant_be_read_is_couldnt_check(tree):
    (tree / "mig").mkdir()
    (tree / "mig" / "a.py").write_bytes(b"flim = 1\xff")
    write(tree, "mig/b.py", "x = 1\n")
    write(tree, EXCEPTIONS, assigned("mig", "flim"))
    assert result(tree).answer is Answer.COULDNT_CHECK
    assert "excuses nothing" not in result(tree).reason


@pytest.mark.parametrize(
    "text",
    [
        "assigned_name = 3\n",
        '[[assigned_name]]\nfolder = "a"\nname = "flim"\n',
        assigned("a", "flim") + 'more = "b"\n',
        assigned("a", "flim").replace('"a"', "3"),
        assigned("", "flim"),
        assigned("a", ""),
        assigned("a", "flim", reason=" "),
        assigned("a\nb", "flim"),
        assigned("a", "flim x"),
        assigned("a", "x.flim"),
        assigned("a", "1flim"),
        assigned("a", "flim = 1"),
        assigned("a", "flim").replace("folder", "file"),
    ],
)
def test_an_assigned_names_list_it_cant_use_is_couldnt_check(tree, text):
    write(tree, EXCEPTIONS, text)
    assert result(tree).answer is Answer.COULDNT_CHECK
    assert EXCEPTIONS.name in result(tree).reason


@pytest.mark.parametrize("extra", ["# flim\n", 'reason = "flim"'])
def test_the_exceptions_list_is_examined_beyond_its_folders_and_names(tree, extra):
    write(tree, "flim.d/a.py", "flim = 1\n")
    text = entry("flim.d", "flim.d") + assigned("flim.d", "flim")
    write(tree, EXCEPTIONS, text)
    assert result(tree).answer is Answer.PASSED
    reason = 'reason = "a tool requires it"'
    changed = text.replace(reason, extra) if extra.startswith("reason") else text + extra
    write(tree, EXCEPTIONS, changed)
    assert f"{EXCEPTIONS.as_posix()}:" in result(tree).reason


def test_the_migrations_folder_has_one_home():
    root = Path(__file__).parents[2]
    word = next(word.word for word in read_list(root).words if word.use == "proposal version")
    folders = {entry.name: entry.folder for entry in read_assigned_names(root)}
    home = VERSIONS.relative_to(root).as_posix()
    assert (folders[word], folders[f"down_{word}"]) == (home, home)
