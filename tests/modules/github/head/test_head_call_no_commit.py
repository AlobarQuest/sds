"""The head read with no commit, as Make asks it: the ask and the reply both ways, for each of the
read's answers, and each shape refusing the other's reply."""

import json

import pytest

from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read
from sds.modules.github.head_call import (
    ASKED,
    COULDNT_READ,
    ask,
    ask_no_commit,
    asked_either,
    read_reply,
    read_reply_no_commit,
    reply,
    reply_no_commit,
)
from tests.modules.github.head.conftest import ANSWERS, COMMIT, HEAD, MARKER, body


def test_the_ask_with_no_commit_is_an_empty_object():
    assert ask_no_commit() == "{}"


def test_the_station_reads_the_ask_with_no_commit_as_none():
    assert asked_either(ask_no_commit()) is None


def test_the_station_reads_the_ask_about_a_commit_as_its_commit():
    assert asked_either(ask(COMMIT)) == COMMIT


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        json.dumps({"commit": "not a commit"}),
        json.dumps({"branch": "main"}),
        json.dumps({"commit": COMMIT, "branch": "main"}),
        json.dumps({"repository": MARKER}),
        None,
    ],
)
def test_the_station_refuses_an_ask_of_another_shape(text):
    with pytest.raises(ValueError) as refused:
        asked_either(text)
    assert MARKER not in str(refused.value)


def test_the_head_comes_back():
    read = read_reply_no_commit(reply_no_commit(GitHubAnswer("made-up", Read.THE_ANSWER, HEAD)))
    assert read == GitHubAnswer(ASKED, Read.THE_ANSWER, HEAD)


def test_couldnt_check_comes_back_with_a_fixed_reason():
    answer = GitHubAnswer("made-up", Read.COULDNT_CHECK, reason="GitHub's own words")
    read = read_reply_no_commit(reply_no_commit(answer))
    assert read == GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason=COULDNT_READ)


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_a_reply_holds_the_answer_and_a_head_only_for_the_answer(answer):
    written = json.loads(reply_no_commit(answer))
    head = {"head"} if answer.answer is Read.THE_ANSWER else set()
    assert set(written) == {"answer"} | head
    assert written["answer"] == answer.answer.value


def test_the_exact_texts():
    the_answer = reply_no_commit(GitHubAnswer("made-up", Read.THE_ANSWER, HEAD))
    couldnt = reply_no_commit(GitHubAnswer("made-up", Read.COULDNT_CHECK, reason="any"))
    assert the_answer == '{"answer":"the answer","head":"' + HEAD + '"}'
    assert couldnt == '{"answer":"couldn\'t check"}'


@pytest.mark.parametrize(
    "answer",
    [
        None,
        "the answer",
        Read.THE_ANSWER,
        GitHubAnswer("made-up", Read.NOT_THERE),
        GitHubAnswer("made-up", Read.THE_ANSWER, "main"),
        GitHubAnswer("made-up", Read.THE_ANSWER, HEAD.upper()),
        GitHubAnswer("made-up", Read.THE_ANSWER, 7),
    ],
)
def test_a_reply_holds_only_a_head_reads_answer(answer):
    with pytest.raises(ValueError):
        reply_no_commit(answer)


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_the_reader_with_no_commit_refuses_a_reply_about_a_commit(answer):
    with pytest.raises(CouldntCheck) as refused:
        read_reply_no_commit(reply(COMMIT, answer))
    assert str(refused.value) == "the reply's keys aren't the head read's for its answer"


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_the_reader_about_a_commit_refuses_a_reply_with_no_commit(answer):
    with pytest.raises(CouldntCheck) as refused:
        read_reply(reply_no_commit(answer), COMMIT)
    assert str(refused.value) == "the reply's keys aren't the head read's for its answer"


def test_a_reply_is_read_strictly_in_fixed_words():
    with pytest.raises(CouldntCheck) as refused:
        read_reply_no_commit(body(commit=None, head=MARKER))
    assert str(refused.value) == "the head in the head read isn't a commit"
