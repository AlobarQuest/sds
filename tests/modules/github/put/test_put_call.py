"""The write as a call: the ask and the reply both ways, for each of the write's answers."""

import json
import secrets

import pytest

from sds.modules.github.answers import CouldntCheck
from sds.modules.github.put_call import ASKED, COULDNT_PUT, ask, asked, read_reply, reply
from sds.modules.github.write_answers import Put, PutAnswer, Why
from tests.modules.github.put.conftest import ANSWERS, CANDIDATE, GITHUBS, OTHER, VERIFIED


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


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_each_answer_comes_back_with_githubs_reason_or_none(answer):
    read = read_reply(reply(CANDIDATE, VERIFIED, answer), CANDIDATE, VERIFIED)
    assert read.githubs_reason == answer.githubs_reason


def test_githubs_refusal_comes_back_with_githubs_reason_and_sds_own_reason():
    answer = PutAnswer("made-up", Put.REFUSED, why=Why.GITHUB, reason="why", githubs_reason=GITHUBS)
    text = reply(CANDIDATE, VERIFIED, answer)
    assert json.loads(text)["githubs_reason"] == GITHUBS
    read = read_reply(text, CANDIDATE, VERIFIED)
    assert read == PutAnswer(
        ASKED, Put.REFUSED, why=Why.GITHUB, reason=Why.GITHUB.value, githubs_reason=GITHUBS
    )


def test_githubs_refusal_with_no_githubs_reason_comes_back_without_one():
    answer = PutAnswer("made-up", Put.REFUSED, why=Why.GITHUB, reason="why")
    read = read_reply(reply(CANDIDATE, VERIFIED, answer), CANDIDATE, VERIFIED)
    assert read == PutAnswer(ASKED, Put.REFUSED, why=Why.GITHUB, reason=Why.GITHUB.value)


def test_githubs_reason_is_part_of_the_replys_text():
    one = PutAnswer("one", Put.REFUSED, why=Why.GITHUB, reason="one", githubs_reason=GITHUBS)
    same = PutAnswer("two", Put.REFUSED, why=Why.GITHUB, reason="two", githubs_reason=GITHUBS)
    other = PutAnswer("one", Put.REFUSED, why=Why.GITHUB, reason="one", githubs_reason="Other")
    none = PutAnswer("one", Put.REFUSED, why=Why.GITHUB, reason="one")
    assert reply(CANDIDATE, VERIFIED, one) == reply(CANDIDATE, VERIFIED, same)
    assert len({reply(CANDIDATE, VERIFIED, each) for each in (one, other, none)}) == 3


@pytest.mark.parametrize("answer", [None, "done", Put.DONE])
def test_a_reply_holds_only_a_writes_answer(answer):
    with pytest.raises(ValueError):
        reply(CANDIDATE, VERIFIED, answer)


def test_a_reply_names_only_commits():
    with pytest.raises(ValueError):
        reply("main", VERIFIED, ANSWERS["done"])


@pytest.mark.parametrize("left_out", ["tree", "candidate_tree"])
def test_a_merged_reply_without_both_trees_is_couldnt_check(left_out):
    merged = PutAnswer(ASKED, Put.MERGED, OTHER, tree=CANDIDATE, candidate_tree=VERIFIED)
    written = json.loads(reply(CANDIDATE, VERIFIED, merged))
    del written[left_out]
    with pytest.raises(CouldntCheck):
        read_reply(json.dumps(written), CANDIDATE, VERIFIED)


def test_only_merged_holds_the_trees():
    with pytest.raises(ValueError, match="trees"):
        PutAnswer(ASKED, Put.DONE, OTHER, tree=CANDIDATE, candidate_tree=CANDIDATE)
