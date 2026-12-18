"""A round's branch delete as a call: the ask and the reply both ways, for each of its answers."""

import json

import pytest

from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer
from sds.modules.github.branch_delete_call import COULDNT_DELETE, ask, asked, read_reply, reply
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.branch_writer import round_branch
from tests.modules.github.branch.conftest import WORK

BRANCH = round_branch(WORK, 1)
COMMIT = "3" * 40
HEAD = "6" * 40
# Distinctive, so a test can show it never reaches the reply's text or a reason.
MARKER = "zz-delete-marker-r4"
ASKED = asked_to_delete(BRANCH, COMMIT)


def body(**changed):
    """A reply's object of deleted, with `changed` keys replaced; None leaves a key out."""
    whole = {"branch": BRANCH, "commit": COMMIT, "answer": BranchDelete.DELETED.value}
    whole |= changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


def test_the_ask_comes_back_as_its_branch_and_commit():
    assert asked(ask(BRANCH, COMMIT)) == (BRANCH, COMMIT)


def test_the_ask_names_the_branch_and_commit_it_will_delete():
    assert json.loads(ask(BRANCH, COMMIT)) == {"branch": BRANCH, "commit": COMMIT}


@pytest.mark.parametrize(
    ("branch", "commit"),
    [("main", COMMIT), ("sds/x/round-1", COMMIT), (None, COMMIT), (BRANCH, "main"), (BRANCH, "")],
)
def test_an_ask_names_only_a_rounds_branch_and_a_commit(branch, commit):
    with pytest.raises(ValueError):
        ask(branch, commit)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "{}",
        json.dumps({"branch": BRANCH}),
        json.dumps({"commit": COMMIT}),
        json.dumps({"branch": "main", "commit": COMMIT}),
        json.dumps({"branch": BRANCH, "commit": "not a commit"}),
        json.dumps({"branch": BRANCH, "commit": COMMIT, "repository": "made-up"}),
        '{"branch": "' + BRANCH + '", "commit": "' + COMMIT + '", "commit": "' + HEAD + '"}',
    ],
)
def test_an_ask_of_another_shape_is_refused(text):
    with pytest.raises(ValueError):
        asked(text)


@pytest.mark.parametrize(
    "answer",
    [
        DeleteAnswer("made-up", BranchDelete.DELETED),
        DeleteAnswer("made-up", BranchDelete.ALREADY_GONE),
        DeleteAnswer("made-up", BranchDelete.LEFT, head=HEAD),
    ],
    ids=["deleted", "already gone", "left"],
)
def test_each_answer_comes_back(answer):
    read = read_reply(reply(BRANCH, COMMIT, answer), BRANCH, COMMIT)
    assert read == DeleteAnswer(ASKED, answer.answer, head=answer.head)


def test_left_holds_the_head_and_nothing_else():
    text = reply(BRANCH, COMMIT, DeleteAnswer("made-up", BranchDelete.LEFT, head=HEAD))
    assert json.loads(text) == {"branch": BRANCH, "commit": COMMIT, "answer": "left", "head": HEAD}


def test_couldnt_check_comes_back_with_a_fixed_reason_and_never_the_modules():
    answer = DeleteAnswer("made-up", BranchDelete.COULDNT_CHECK, reason=f"{MARKER} GitHub said")
    text = reply(BRANCH, COMMIT, answer)
    assert MARKER not in text
    read = read_reply(text, BRANCH, COMMIT)
    assert read == DeleteAnswer(ASKED, BranchDelete.COULDNT_CHECK, reason=COULDNT_DELETE)


def test_the_same_answer_gives_the_same_text():
    answer = DeleteAnswer("made-up", BranchDelete.DELETED)
    assert reply(BRANCH, COMMIT, answer) == reply(BRANCH, COMMIT, answer)


@pytest.mark.parametrize("answer", [None, "deleted", BranchDelete.DELETED])
def test_a_reply_holds_only_a_deletes_answer(answer):
    with pytest.raises(ValueError):
        reply(BRANCH, COMMIT, answer)
