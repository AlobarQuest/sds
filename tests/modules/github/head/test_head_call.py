"""The head read as a call: the ask and the reply both ways, for each of the read's answers."""

import json
import secrets

import pytest

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.head_call import ASKED, COULDNT_READ, ask, asked, read_reply, reply
from tests.modules.github.head.conftest import ANSWERS, COMMIT, HEAD, OTHER


def test_the_ask_comes_back_as_its_commit():
    commit = secrets.token_hex(20)
    assert asked(ask(commit)) == commit


def test_the_ask_names_only_the_commit():
    assert json.loads(ask(COMMIT)) == {"commit": COMMIT}


@pytest.mark.parametrize("commit", ["main", "A" * 40, "a" * 39, "", None])
def test_an_ask_names_only_a_commit(commit):
    with pytest.raises(ValueError):
        ask(commit)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "{}",
        json.dumps({"commit": "not a commit"}),
        json.dumps({"commit": COMMIT, "branch": "main"}),
        json.dumps({"commit": COMMIT, "repository": "made-up"}),
        '{"commit": "' + COMMIT + '", "commit": "' + OTHER + '"}',
    ],
)
def test_an_ask_of_another_shape_is_refused(text):
    with pytest.raises(ValueError):
        asked(text)


def test_the_head_comes_back_and_is_not_compared_with_the_commit():
    read = read_reply(reply(COMMIT, GitHubAnswer("made-up", Read.THE_ANSWER, HEAD)), COMMIT)
    assert read == GitHubAnswer(ASKED, Read.THE_ANSWER, HEAD)


def test_a_head_at_the_commit_comes_back_as_the_commit():
    read = read_reply(reply(COMMIT, GitHubAnswer("made-up", Read.THE_ANSWER, COMMIT)), COMMIT)
    assert read == GitHubAnswer(ASKED, Read.THE_ANSWER, COMMIT)


def test_couldnt_check_comes_back_with_a_fixed_reason():
    answer = GitHubAnswer("made-up", Read.COULDNT_CHECK, reason="GitHub's own words")
    read = read_reply(reply(COMMIT, answer), COMMIT)
    assert read == GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason=COULDNT_READ)


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_a_reply_holds_the_commit_the_answer_and_a_head_only_for_the_answer(answer):
    written = json.loads(reply(COMMIT, answer))
    head = {"head"} if answer.answer is Read.THE_ANSWER else set()
    assert set(written) == {"commit", "answer"} | head
    assert (written["commit"], written["answer"]) == (COMMIT, answer.answer.value)


def test_the_same_answer_gives_the_same_text():
    one = GitHubAnswer("one", Read.COULDNT_CHECK, reason="one reason")
    other = GitHubAnswer("other", Read.COULDNT_CHECK, reason="another reason")
    assert reply(COMMIT, one) == reply(COMMIT, other)


def test_a_fresh_read_asks_the_same_way():
    assert ask(COMMIT) == ask(COMMIT)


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
        reply(COMMIT, answer)


def test_a_reply_names_only_a_commit():
    with pytest.raises(ValueError):
        reply("main", ANSWERS["the head is the commit"])


def test_the_reply_read_is_the_one_for_the_commit_asked():
    with pytest.raises(ValueError):
        read_reply(reply(COMMIT, ANSWERS["the head is the commit"]), "main")
