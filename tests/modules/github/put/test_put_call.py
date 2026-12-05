"""The write as a call: the ask and the reply both ways, for each of the write's answers."""

import json
import secrets

import pytest

from sds.modules.github.put_call import ASKED, COULDNT_PUT, ask, asked, read_reply, reply
from sds.modules.github.write_answers import Put, PutAnswer, Why
from tests.modules.github.put.conftest import ANSWERS, CANDIDATE, OTHER, VERIFIED


def test_the_ask_comes_back_as_its_candidate_and_verified():
    candidate, verified = secrets.token_hex(20), secrets.token_hex(20)
    assert asked(ask(candidate, verified)) == (candidate, verified)


def test_the_ask_names_only_the_candidate_and_verified():
    assert set(json.loads(ask(CANDIDATE, VERIFIED))) == {"candidate", "verified"}


@pytest.mark.parametrize(
    ("candidate", "verified"), [(CANDIDATE, "main"), ("app/menu.py", VERIFIED), ("", "")]
)
def test_an_ask_names_only_commits(candidate, verified):
    with pytest.raises(ValueError):
        ask(candidate, verified)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        json.dumps({"candidate": CANDIDATE}),
        json.dumps({"candidate": CANDIDATE, "verified": VERIFIED, "repository": "made-up"}),
        json.dumps({"candidate": CANDIDATE, "verified": "not a commit"}),
        '{"candidate": "'
        + CANDIDATE
        + '", "verified": "'
        + VERIFIED
        + '", "verified": "'
        + OTHER
        + '"}',
    ],
)
def test_an_ask_of_another_shape_is_refused(text):
    with pytest.raises(ValueError):
        asked(text)


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_each_answer_comes_back_with_its_commit_and_why(answer):
    read = read_reply(reply(CANDIDATE, VERIFIED, answer), CANDIDATE, VERIFIED)
    assert (read.answer, read.commit, read.why) == (answer.answer, answer.commit, answer.why)
    assert read.asked == ASKED


@pytest.mark.parametrize("why", list(Why))
def test_a_refusal_comes_back_with_its_case_in_sds_own_words(why):
    answer = PutAnswer("made-up", Put.REFUSED, why=why, reason="GitHub's own words")
    read = read_reply(reply(CANDIDATE, VERIFIED, answer), CANDIDATE, VERIFIED)
    assert read.reason == why.value


def test_couldnt_check_comes_back_with_a_fixed_reason():
    answer = PutAnswer("made-up", Put.COULDNT_CHECK, reason="GitHub's own words")
    read = read_reply(reply(CANDIDATE, VERIFIED, answer), CANDIDATE, VERIFIED)
    assert (read.answer, read.reason) == (Put.COULDNT_CHECK, COULDNT_PUT)


def test_the_same_answer_gives_the_same_text():
    one = PutAnswer("one", Put.REFUSED, why=Why.GITHUB, reason="one reason")
    other = PutAnswer("other", Put.REFUSED, why=Why.GITHUB, reason="another reason")
    assert reply(CANDIDATE, VERIFIED, one) == reply(CANDIDATE, VERIFIED, other)


@pytest.mark.parametrize("answer", [None, "done", Put.DONE])
def test_a_reply_holds_only_a_writes_answer(answer):
    with pytest.raises(ValueError):
        reply(CANDIDATE, VERIFIED, answer)


def test_a_reply_names_only_commits():
    with pytest.raises(ValueError):
        reply("main", VERIFIED, ANSWERS["done"])
