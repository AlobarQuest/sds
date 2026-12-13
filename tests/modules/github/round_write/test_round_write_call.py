"""The round's write as a call: the ask's text, and the reply's, the same for the same answer."""

import json

import pytest

from sds.identity_and_secrets.landlord_replies import Refusal
from sds.modules.github.branch_answers import Why
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.round_write import RoundAsk, RoundWrite
from sds.modules.github.round_write_call import (
    ASK_KEYS,
    COULDNT_WRITE,
    MODULE,
    ask,
    asked,
    read_reply,
    reply,
)
from tests.modules.github.branch.conftest import COMMIT, HELLO
from tests.modules.github.round_write.conftest import ANSWERS, ASKED, BRANCH, LAUNCH, gits_blob_id

MARKER = "zz-round-write-marker-q7"


def test_the_call_is_to_the_github_module():
    assert MODULE == GITHUB


def test_an_ask_round_trips():
    text = ask(ASKED)
    assert set(json.loads(text)) == ASK_KEYS
    assert asked(text) == ASKED


def test_the_ask_holds_the_rounds_values_in_order():
    assert json.loads(ask(ASKED)) == {
        "work": ASKED.work,
        "round": ASKED.round,
        "launch": LAUNCH,
        "base": ASKED.base,
        "message": ASKED.message,
    }


def _ask(**changed):
    whole = json.loads(ask(ASKED)) | changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


@pytest.mark.parametrize(
    "text",
    [
        f"not JSON {MARKER}",
        json.dumps([MARKER]),
        _ask(more=MARKER),
        _ask(work=None),
        _ask(round=None),
        _ask(launch=None),
        _ask(base=None),
        _ask(message=None),
        _ask(work=f" {MARKER}"[:1]),
        _ask(round=0),
        _ask(round="1"),
        _ask(round=True),
        _ask(round=1.0),
        _ask(launch=f"Not-{MARKER}"),
        _ask(base=f"{MARKER}"),
        _ask(base="A" * 40),
        _ask(message=" "),
        _ask(content=MARKER),
    ],
)
def test_an_ask_of_any_other_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        asked(text)
    assert MARKER not in str(refused.value)


@pytest.mark.parametrize("text", [b"{}", None])
def test_an_ask_that_isnt_text_is_refused(text):
    with pytest.raises(ValueError):
        asked(text)


@pytest.mark.parametrize(
    "fields",
    [
        {"round": 0},
        {"round": True},
        {"work": ""},
        {"launch": "Client_A"},
        {"base": "a" * 39},
        {"message": ""},
    ],
)
def test_a_round_ask_of_another_shape_is_refused(fields):
    with pytest.raises(ValueError):
        RoundAsk(**(vars(ASKED) | fields))


@pytest.mark.parametrize("name", list(ANSWERS))
def test_every_reply_round_trips(name):
    sent = ANSWERS[name]
    back = read_reply(reply(ASKED, sent), ASKED)
    expected = sent if sent.answer is not RoundWrite.COULDNT_CHECK else None
    if expected is None:
        assert (back.answer, back.reason) == (RoundWrite.COULDNT_CHECK, COULDNT_WRITE)
    else:
        assert back == expected


@pytest.mark.parametrize("name", list(ANSWERS))
def test_the_same_answer_gives_the_same_text(name):
    assert reply(ASKED, ANSWERS[name]) == reply(ASKED, ANSWERS[name])


@pytest.mark.parametrize(
    ("name", "added"),
    [
        ("written", {"commit", "branch", "files"}),
        ("already there", {"commit", "branch", "files"}),
        ("nothing to write", set()),
        ("unwritable", {"unwritable"}),
        ("running", set()),
        ("gone", set()),
        ("refused: TAKEN", {"why"}),
        ("refused: NOT_ON_THE_LIST", {"why"}),
        ("refused: GITHUB, with GitHub's reason", {"why", "githubs_reason"}),
        ("couldn't check", set()),
    ],
)
def test_each_reply_holds_only_its_answers_keys(name, added):
    body = json.loads(reply(ASKED, ANSWERS[name]))
    assert set(body) == {"work", "round", "launch", "base", "answer"} | added
    assert body["answer"] == ANSWERS[name].answer.value


@pytest.mark.parametrize("name", list(ANSWERS))
def test_no_reply_holds_the_asks_message(name):
    text = reply(ASKED, ANSWERS[name])
    assert "message" not in json.loads(text)
    assert ASKED.message not in text


def test_a_written_reply_lists_each_files_path_mode_and_blob_id():
    body = json.loads(reply(ASKED, ANSWERS["written"]))
    assert body["branch"] == BRANCH
    assert body["files"] == [
        {"path": "bin/run", "mode": "100755", "blob": gits_blob_id(b"")},
        {"path": "old/notes.txt", "removed": True},
        {"path": "src/hello.txt", "mode": "100644", "blob": gits_blob_id(HELLO)},
    ]


def test_a_couldnt_check_reply_holds_no_reason():
    assert "no answer" not in reply(ASKED, ANSWERS["couldn't check"])


@pytest.mark.parametrize(
    ("asked_of", "answer"),
    [
        (vars(ASKED), ANSWERS["gone"]),
        (ASKED, vars(ANSWERS["gone"])),
        (RoundAsk(ASKED.work, 2, LAUNCH, ASKED.base, ASKED.message), ANSWERS["written"]),
        (RoundAsk(ASKED.work, 1, LAUNCH, COMMIT, "m"), ANSWERS["written"]),
    ],
    ids=["not an ask", "not an answer", "another round's branch", "the commit is the base"],
)
def test_reply_refuses_what_isnt_this_rounds_answer(asked_of, answer):
    with pytest.raises(ValueError):
        reply(asked_of, answer)


def test_a_refusals_value_names_one_case_of_one_kind():
    """`why` names the landlord's refusal or the writer's case by its value alone, so no value is
    both."""
    assert {each.value for each in Refusal}.isdisjoint(each.value for each in Why)
