"""The files read as a call: the ask and the reply both ways, and a strict read of the reply."""

import json
import secrets

import pytest

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.files_changed_call import (
    ASKED,
    COULDNT_READ,
    ask,
    asked,
    read_reply,
    reply,
)

BASE = "a" * 40
COMMIT = "b" * 40
OTHER = "c" * 40
PATHS = frozenset({"app/menu.py", "docs/menu.md"})


def answer(paths=PATHS):
    return GitHubAnswer(ASKED, Read.THE_ANSWER, paths)


def couldnt_check():
    return GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="the candidate isn't built on its base")


def body(**changed):
    """A reply's object with the answer, with `changed` keys replaced; None leaves a key out."""
    whole = {
        "base": BASE,
        "commit": COMMIT,
        "answer": Read.THE_ANSWER.value,
        "paths": sorted(PATHS),
    }
    whole |= changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


def test_the_ask_comes_back_as_its_base_and_commit():
    base, commit = secrets.token_hex(20), secrets.token_hex(20)
    assert asked(ask(base, commit)) == (base, commit)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        '{"base": "' + BASE + '"}',
        '{"base": "' + BASE + '", "commit": "' + COMMIT + '", "more": 1}',
        '{"base": "' + BASE + '", "commit": "not a commit"}',
        '{"base": "' + BASE + '", "commit": "' + COMMIT + '", "commit": "' + OTHER + '"}',
    ],
)
def test_an_ask_of_another_shape_is_refused(text):
    with pytest.raises(ValueError):
        asked(text)


def test_an_ask_names_only_commits():
    with pytest.raises(ValueError):
        ask(BASE, "app/menu.py")


def test_the_answer_comes_back_with_its_paths():
    assert read_reply(reply(BASE, COMMIT, answer()), BASE, COMMIT) == answer()


def test_no_paths_come_back_as_no_paths():
    empty = answer(frozenset())
    assert read_reply(reply(BASE, COMMIT, empty), BASE, COMMIT) == empty


def test_couldnt_check_comes_back_as_couldnt_check_with_no_paths():
    text = reply(BASE, COMMIT, couldnt_check())
    assert set(json.loads(text)) == {"base", "commit", "answer"}
    read = read_reply(text, BASE, COMMIT)
    assert read.answer is Read.COULDNT_CHECK
    assert read.value is None
    assert read.reason == COULDNT_READ


def test_couldnt_check_comes_back_with_githubs_status_and_nothing_else_of_its():
    told = GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="GitHub said something", status=403)
    text = reply(BASE, COMMIT, told)
    assert "GitHub said" not in text
    read = read_reply(text, BASE, COMMIT)
    assert (read.answer, read.reason, read.status) == (Read.COULDNT_CHECK, COULDNT_READ, 403)


def test_the_same_read_gives_the_same_text():
    one = reply(BASE, COMMIT, answer(frozenset(["b", "a", "c"])))
    other = reply(BASE, COMMIT, answer(frozenset(["c", "b", "a"])))
    assert one == other


def test_a_reply_of_not_there_isnt_written():
    with pytest.raises(ValueError):
        reply(BASE, COMMIT, GitHubAnswer(ASKED, Read.NOT_THERE))


@pytest.mark.parametrize("paths", [frozenset({""}), frozenset({" "})])
def test_a_reply_with_an_empty_path_isnt_written(paths):
    with pytest.raises(ValueError):
        reply(BASE, COMMIT, answer(paths))


MALFORMED = {
    "not JSON": "not JSON",
    "a list": json.dumps([BASE, COMMIT]),
    "text": json.dumps("the answer"),
    "an unknown key": body(more="x"),
    "no base": body(base=None),
    "no commit": body(commit=None),
    "no answer": body(answer=None),
    "no paths with the answer": body(paths=None),
    "paths with couldn't check": body(answer=Read.COULDNT_CHECK.value),
    "an unknown answer": body(answer="fine"),
    "an answer that isn't text": body(answer=True),
    "a constant": body().replace('"answer": "the answer"', '"answer": NaN'),
    "a constant in the paths": body(paths=["a"]).replace('["a"]', "[Infinity]"),
    "a duplicate key": body().replace('"answer"', '"base": "' + BASE + '", "answer"'),
    "a duplicate path": body(paths=["app/menu.py", "app/menu.py"]),
    "an empty path": body(paths=[""]),
    "a blank path": body(paths=["  "]),
    "a path that isn't text": body(paths=[1]),
    "paths that aren't a list": body(paths="app/menu.py"),
    "a base that isn't a commit": body(base="A" * 40),
    "a commit that isn't a commit": body(commit=COMMIT[:39]),
    "a commit that isn't text": body(commit=7),
    "not there": body(answer=Read.NOT_THERE.value, paths=None),
    "another base": body(base=OTHER),
    "another commit": body(commit=OTHER),
    "deep nesting": '{"base": ' + "[" * 100_000 + "]" * 100_000 + "}",
    "not text at all": b"{}",
    "a status with the answer": body(status=403),
    "a status that isn't one": body(answer=Read.COULDNT_CHECK.value, paths=None, status="403"),
}


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_a_reply_of_any_other_shape_is_couldnt_check(text):
    read = read_reply(text, BASE, COMMIT)
    assert read.answer is Read.COULDNT_CHECK
    assert read.value is None
    assert read.reason.strip()


def test_a_reply_that_compares_the_commits_the_other_way_is_couldnt_check():
    swapped = reply(COMMIT, BASE, answer())
    assert read_reply(swapped, BASE, COMMIT).answer is Read.COULDNT_CHECK


def test_each_kind_of_refusal_says_why_in_its_own_words():
    def reason(name):
        return read_reply(MALFORMED[name], BASE, COMMIT).reason

    kinds = [
        "not JSON",
        "an unknown key",
        "an unknown answer",
        "a duplicate path",
        "an empty path",
        "paths that aren't a list",
        "a commit that isn't a commit",
        "not there",
        "another commit",
    ]
    assert len({reason(name) for name in kinds}) == len(kinds)
    assert reason("a list") == reason("not JSON")
    assert reason("another base") == reason("another commit")
    assert COULDNT_READ not in {reason(name) for name in kinds}


def test_no_reason_repeats_the_reply():
    marker = "zz-distinctive-reply-path-q7"
    for text in (body(paths=[marker, marker]), body(paths=[marker], more=marker)):
        assert marker not in read_reply(text, BASE, COMMIT).reason
