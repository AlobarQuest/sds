"""The locked version read as a call: the ask and the reply both ways, and a strict read of it."""

import json

import pytest

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.locked_version_call import (
    ASKED_AT_BASE,
    ASKED_AT_COMMIT,
    COULDNT_READ,
    ask,
    asked,
    read_reply,
    reply,
)

NAME = "@types/node"
BASE = "a" * 40
COMMIT = "b" * 40
OTHER = "c" * 40


def at_base(version="20.1.0"):
    return GitHubAnswer(ASKED_AT_BASE, Read.THE_ANSWER, version)


def at_commit(version="21.0.0"):
    return GitHubAnswer(ASKED_AT_COMMIT, Read.THE_ANSWER, version)


def couldnt_check(asked_for=ASKED_AT_COMMIT):
    return GitHubAnswer(asked_for, Read.COULDNT_CHECK, reason="GitHub answered 500")


def body(side=None, **changed):
    """A reply's object with both answers, with `changed` keys replaced and the commit's side
    replaced by `side`; None leaves a key out."""
    whole = {
        "name": NAME,
        "base": BASE,
        "commit": COMMIT,
        "at_base": {"answer": Read.THE_ANSWER.value, "version": "20.1.0"},
        "at_commit": side if side is not None else {"answer": "the answer", "version": "21.0.0"},
    }
    whole |= changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


def test_the_ask_comes_back_as_its_name_base_and_commit():
    assert asked(ask(NAME, BASE, COMMIT)) == (NAME, BASE, COMMIT)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        json.dumps({"name": NAME, "base": BASE}),
        json.dumps({"name": NAME, "base": BASE, "commit": COMMIT, "more": 1}),
        json.dumps({"name": NAME, "base": BASE, "commit": "not a commit"}),
        json.dumps({"name": "a/b/c", "base": BASE, "commit": COMMIT}),
        json.dumps({"name": 7, "base": BASE, "commit": COMMIT}),
        '{"name": "x", "base": "' + BASE + '", "commit": "' + COMMIT + '", "name": "y"}',
    ],
)
def test_an_ask_of_another_shape_is_refused(text):
    with pytest.raises(ValueError):
        asked(text)


@pytest.mark.parametrize(
    ("name", "base", "commit"),
    [("not npm's form", BASE, COMMIT), (NAME, "main", COMMIT), (NAME, BASE, "app/menu.py")],
)
def test_an_ask_names_only_a_dependency_and_two_commits(name, base, commit):
    with pytest.raises(ValueError) as refused:
        ask(name, base, commit)
    assert name not in str(refused.value)


def test_both_answers_come_back_with_their_versions():
    text = reply(NAME, BASE, COMMIT, at_base(), at_commit())
    assert read_reply(text, NAME, BASE, COMMIT) == (at_base(), at_commit())


def test_not_there_comes_back_as_not_there_on_its_own_side():
    gone = GitHubAnswer(ASKED_AT_COMMIT, Read.NOT_THERE)
    text = reply(NAME, BASE, COMMIT, at_base(), gone)
    assert json.loads(text)["at_commit"] == {"answer": "not there"}
    assert read_reply(text, NAME, BASE, COMMIT) == (at_base(), gone)


def test_couldnt_check_comes_back_on_its_own_side_with_no_version_or_reason():
    text = reply(NAME, BASE, COMMIT, couldnt_check(ASKED_AT_BASE), at_commit())
    assert json.loads(text)["at_base"] == {"answer": "couldn't check"}
    base_read, commit_read = read_reply(text, NAME, BASE, COMMIT)
    assert base_read.answer is Read.COULDNT_CHECK
    assert base_read.value is None
    assert base_read.reason == COULDNT_READ
    assert commit_read == at_commit()


def test_the_same_reads_give_the_same_text():
    assert reply(NAME, BASE, COMMIT, at_base(), at_commit()) == reply(
        NAME, BASE, COMMIT, at_base(), at_commit()
    )


@pytest.mark.parametrize("version", ["", "  "])
def test_a_reply_with_a_blank_version_isnt_written(version):
    with pytest.raises(ValueError):
        reply(NAME, BASE, COMMIT, at_base(version), at_commit())


def test_a_reply_names_only_a_dependency_and_two_commits():
    with pytest.raises(ValueError):
        reply("a/b/c", BASE, COMMIT, at_base(), at_commit())
    with pytest.raises(ValueError):
        reply(NAME, BASE, "main", at_base(), at_commit())


MALFORMED = {
    "not JSON": "not JSON",
    "a list": json.dumps([NAME, BASE, COMMIT]),
    "not text at all": b"{}",
    "an unknown key": body(more="x"),
    "no name": body(name=None),
    "no base": body(base=None),
    "no commit": body(commit=None),
    "no base side": body(at_base=None),
    "no commit side": body(at_commit=None),
    "a side that isn't an object": body(side=["the answer", "21.0.0"]),
    "a side with no answer": body(side={"version": "21.0.0"}),
    "an unknown answer": body(side={"answer": "fine"}),
    "an answer that isn't text": body(side={"answer": True}),
    "no version with the answer": body(side={"answer": "the answer"}),
    "a version with not there": body(side={"answer": "not there", "version": "1.0.0"}),
    "a version with couldn't check": body(side={"answer": "couldn't check", "version": "1.0.0"}),
    "a reason with couldn't check": body(side={"answer": "couldn't check", "reason": "x"}),
    "an unknown key in a side": body(side={"answer": "the answer", "version": "1", "more": 1}),
    "a blank version": body(side={"answer": "the answer", "version": " "}),
    "a version that isn't text": body(side={"answer": "the answer", "version": 21}),
    "a constant": body().replace('"version": "21.0.0"', '"version": NaN'),
    "a duplicate key": body().replace('"base"', '"name": "x", "base"', 1),
    "a duplicate key in a side": body(side={"answer": "not there"}).replace(
        '{"answer": "not there"}', '{"answer": "not there", "answer": "not there"}'
    ),
    "a name that isn't text": body(name=7),
    "a base that isn't a commit": body(base="A" * 40),
    "a commit that isn't a commit": body(commit=COMMIT[:39]),
    "another name": body(name="left-pad"),
    "another base": body(base=OTHER),
    "another commit": body(commit=OTHER),
    "deep nesting": '{"name": ' + "[" * 100_000 + "]" * 100_000 + "}",
}


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_a_reply_of_any_other_shape_is_couldnt_check_on_both_sides(text):
    base_read, commit_read = read_reply(text, NAME, BASE, COMMIT)
    assert base_read.answer is Read.COULDNT_CHECK
    assert commit_read.answer is Read.COULDNT_CHECK
    assert base_read.value is None and commit_read.value is None
    assert base_read.reason.strip()
    assert base_read.reason == commit_read.reason
    assert base_read.reason != COULDNT_READ


def test_a_reply_with_its_sides_the_other_way_round_is_couldnt_check():
    swapped = reply(NAME, COMMIT, BASE, at_base(), at_commit())
    assert read_reply(swapped, NAME, BASE, COMMIT)[0].answer is Read.COULDNT_CHECK


def test_each_kind_of_refusal_says_why_in_its_own_words():
    def reason(kind):
        return read_reply(MALFORMED[kind], NAME, BASE, COMMIT)[0].reason

    kinds = [
        "not JSON",
        "an unknown key",
        "a side that isn't an object",
        "an unknown answer",
        "no version with the answer",
        "a blank version",
        "a commit that isn't a commit",
        "a name that isn't text",
        "another commit",
    ]
    assert len({reason(kind) for kind in kinds}) == len(kinds)
    assert reason("a list") == reason("not JSON")
    assert reason("another name") == reason("another base") == reason("another commit")


def test_no_reason_repeats_the_reply():
    marker = "zz-distinctive-reply-version-q7"
    texts = [
        body(side={"answer": "the answer", "version": marker, "more": marker}),
        body(name=marker),
        body(more=marker),
    ]
    for text in texts:
        for read in read_reply(text, NAME, BASE, COMMIT):
            assert marker not in read.reason
            assert NAME not in read.reason


def test_reading_a_reply_takes_only_a_dependency_and_two_commits():
    text = reply(NAME, BASE, COMMIT, at_base(), at_commit())
    with pytest.raises(ValueError):
        read_reply(text, "a/b/c", BASE, COMMIT)
    with pytest.raises(ValueError):
        read_reply(text, NAME, "main", COMMIT)
