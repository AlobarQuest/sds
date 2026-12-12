"""A rollback as a call: the ask and the reply both ways, for each of its answers."""

import json

import pytest

from sds.modules.github.revert_answers import Revert, RevertAnswer, Why
from sds.modules.github.revert_call import ASKED, COULDNT_REVERT, ask, asked, read_reply, reply
from sds.modules.github.revert_writer import Rollback

WORK = "add a request: the contact form"
MERGED = "4" * 40
BEFORE = "5" * 40
REVERT = "7" * 40
TREE = "e" * 40
ROLLBACK = Rollback(WORK, MERGED, BEFORE)
# Distinctive, so a test can show it never reaches the reply's text or a reason.
MARKER = "zz-revert-marker-r7"


def body(**changed):
    """A reply's object of done, with `changed` keys replaced; None leaves a key out."""
    whole = {
        "work": WORK,
        "merged": MERGED,
        "before": BEFORE,
        "answer": Revert.DONE.value,
        "commit": REVERT,
        "tree": TREE,
    }
    whole |= changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


ANSWERS = [
    RevertAnswer("x", Revert.DONE, REVERT, tree=TREE),
    RevertAnswer("x", Revert.ALREADY_THERE, REVERT),
    RevertAnswer("x", Revert.REFUSED, why=Why.BRANCH_MOVED, reason="x"),
    RevertAnswer("x", Revert.REFUSED, why=Why.NOT_THE_MERGE, reason="x"),
    RevertAnswer("x", Revert.REFUSED, why=Why.GITHUB, reason="x", githubs_reason="Protected"),
    RevertAnswer("x", Revert.REFUSED, why=Why.GITHUB, reason="x"),
    RevertAnswer("x", Revert.COULDNT_CHECK, reason=f"a reason with {MARKER}"),
]


def test_the_ask_comes_back_as_its_rollback():
    assert asked(ask(WORK, MERGED, BEFORE)) == ROLLBACK


def test_the_ask_names_the_work_and_both_commits():
    assert json.loads(ask(WORK, MERGED, BEFORE)) == {
        "work": WORK,
        "merged": MERGED,
        "before": BEFORE,
    }


@pytest.mark.parametrize(
    ("work", "merged", "before"),
    [
        ("", MERGED, BEFORE),
        (WORK, "main", BEFORE),
        (WORK, MERGED, "5" * 39),
        (WORK, MERGED, MERGED),
    ],
)
def test_an_ask_names_only_a_work_and_two_commits(work, merged, before):
    with pytest.raises(ValueError):
        ask(work, merged, before)


@pytest.mark.parametrize(
    "text",
    [
        MARKER,
        json.dumps({"work": WORK, "merged": MERGED}),
        json.dumps({"work": 7, "merged": MERGED, "before": BEFORE}),
        json.dumps({"work": WORK, "merged": MARKER, "before": BEFORE}),
        json.dumps({"work": WORK, "merged": MERGED, "before": BEFORE, "x": MARKER}),
    ],
)
def test_an_ask_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        asked(text)
    assert MARKER not in str(refused.value)


@pytest.mark.parametrize("answer", ANSWERS, ids=lambda answer: answer.answer.value)
def test_each_answer_comes_back_without_its_reason(answer):
    back = read_reply(reply(ROLLBACK, answer), ROLLBACK)
    assert (back.answer, back.commit, back.tree, back.why, back.githubs_reason) == (
        answer.answer,
        answer.commit,
        answer.tree,
        answer.why,
        answer.githubs_reason,
    )
    assert back.asked == ASKED
    assert MARKER not in reply(ROLLBACK, answer)


def test_couldnt_check_comes_back_in_fixed_words():
    back = read_reply(reply(ROLLBACK, ANSWERS[-1]), ROLLBACK)
    assert back.reason == COULDNT_REVERT


def test_a_refusal_comes_back_with_its_case_as_its_reason():
    back = read_reply(reply(ROLLBACK, ANSWERS[2]), ROLLBACK)
    assert back.reason == Why.BRANCH_MOVED.value


def test_the_same_answer_gives_the_same_text():
    assert reply(ROLLBACK, ANSWERS[0]) == reply(ROLLBACK, ANSWERS[0])


@pytest.mark.parametrize("given", [(ROLLBACK, "done"), ("a rollback", ANSWERS[0])])
def test_a_reply_holds_a_rollback_and_its_answer(given):
    with pytest.raises(ValueError):
        reply(*given)


@pytest.mark.parametrize("rollback", ["a rollback", (WORK, MERGED, BEFORE)])
def test_a_reply_is_read_for_a_rollback(rollback):
    with pytest.raises(ValueError):
        read_reply(body(), rollback)
