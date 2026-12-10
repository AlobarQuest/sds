"""A round's write refuses its caller's input of the wrong shape before anything is sent, and the
refusal never repeats what it refused."""

import pytest

from sds.modules.github.branch_writer import Removed, Written

# Distinctive, so a test can show a refusal never repeats it.
MARKER = "zz-branch-marker"


def written(path=f"{MARKER}/a.txt", content=b"x", mode="100644"):
    return Written(path, content, mode)


@pytest.mark.parametrize(
    "path",
    [
        "",
        " ",
        f"/{MARKER}",
        f"{MARKER}/",
        f"{MARKER}//a",
        f"{MARKER}/../a",
        f"./{MARKER}",
        f"{MARKER}\x00a",
        f".git/{MARKER}",
        f"{MARKER}/.git/config",
        f"{MARKER}/.GIT",
        f"{MARKER}\ud800",
        None,
        b"a.txt",
    ],
)
@pytest.mark.parametrize("make", [written, Removed], ids=["written", "removed"])
def test_a_path_of_the_wrong_shape_is_refused_without_repeating_it(make, path):
    with pytest.raises(ValueError) as refused:
        make(path=path)
    assert MARKER not in str(refused.value)


@pytest.mark.parametrize(
    ("mode", "named"),
    [("120000", "symlink"), ("160000", "submodule"), ("040000", "folder")],
)
def test_a_mode_that_isnt_a_regular_files_is_refused_by_name(mode, named):
    with pytest.raises(ValueError, match=named):
        written(mode=mode)


@pytest.mark.parametrize("mode", ["100664", "644", "", None, 100644, ["100644"], f"{MARKER}"])
def test_any_other_mode_is_refused_without_repeating_it(mode):
    with pytest.raises(ValueError) as refused:
        written(mode=mode)
    assert MARKER not in str(refused.value)


@pytest.mark.parametrize("content", ["text", None, bytearray(b"x"), memoryview(b"x")])
def test_content_that_isnt_bytes_is_refused(content):
    with pytest.raises(ValueError):
        written(content=content)


@pytest.mark.parametrize(
    "given",
    [
        {"changes": ()},
        {"changes": []},
        {"changes": None},
        {"changes": [("a.txt", b"x", "100644")]},
        {"changes": [Written("a.txt", b"x", "100644"), Removed("a.txt")]},
        {"changes": [Removed("a.txt"), Removed("a.txt")]},
        {"message": ""},
        {"message": " \n"},
        {"message": None},
        {"message": "round \ud800"},
        {"base": "A" * 40},
        {"base": "a" * 39},
        {"base": None},
        {"round": 0},
        {"round": -1},
        {"round": True},
        {"round": 1.0},
        {"round": "1"},
        {"work": ""},
        {"work": None},
        {"work": "work \ud800"},
    ],
)
def test_input_of_the_wrong_shape_is_refused_and_sends_nothing(write_round, github, given):
    with pytest.raises(ValueError):
        write_round(**given)
    assert github.sent == []


def test_a_path_given_twice_is_refused_without_repeating_it(write_round, github):
    twice = [Removed(f"{MARKER}.txt"), Written(f"{MARKER}.txt", b"x", "100644")]
    with pytest.raises(ValueError) as refused:
        write_round(changes=twice)
    assert MARKER not in str(refused.value)
    assert github.sent == []
