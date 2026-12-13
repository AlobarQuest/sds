"""The spec form read as a call: the ask and the reply both ways, and a strict read of the reply."""

import json
from typing import Any

import pytest

from sds.modules.github.answers import CouldntCheck
from sds.modules.toolchain.npm import Refusal, SpecForm
from sds.modules.toolchain.spec_form_call import MODULE, ask, asked, read_reply, reply
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead
from tests.modules.toolchain.conftest import NAME, SCOPED
from tests.modules.toolchain.spec_form.conftest import COMMIT, OTHER_COMMIT

ASK = ask(NAME, COMMIT)
NOT_AN_ANSWER: Any = "form"
ANSWERS = [
    *(SpecFormAnswer(SpecFormRead.FORM, form=form) for form in SpecForm),
    *(SpecFormAnswer(SpecFormRead.REFUSED, refusal=refusal) for refusal in Refusal),
    SpecFormAnswer(SpecFormRead.NO_MANIFEST),
    SpecFormAnswer(SpecFormRead.COULDNT_CHECK),
]


def test_the_module_is_the_toolchains():
    assert MODULE == "toolchain"


@pytest.mark.parametrize("name", [NAME, SCOPED])
def test_the_ask_comes_back_as_its_name_and_commit(name):
    assert asked(ask(name, COMMIT)) == (name, COMMIT)


def test_the_ask_holds_exactly_the_name_and_the_commit():
    assert json.loads(ASK) == {"name": NAME, "commit": COMMIT}


@pytest.mark.parametrize(("name", "commit"), [("not a name", COMMIT), (NAME, "x"), (None, COMMIT)])
def test_an_ask_for_anything_but_a_name_and_a_commit_is_refused(name, commit):
    with pytest.raises(ValueError):
        ask(name, commit)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "not json",
        json.dumps({"name": NAME}),
        json.dumps({"name": NAME, "commit": COMMIT, "more": 1}),
        json.dumps({"name": "not a name", "commit": COMMIT}),
        json.dumps({"name": NAME, "commit": "x"}),
        json.dumps({"name": 7, "commit": COMMIT}),
        '{"name": "left-pad", "name": "left-pad", "commit": "' + COMMIT + '"}',
    ],
)
def test_an_ask_of_another_shape_is_refused(text):
    with pytest.raises(ValueError):
        asked(text)


@pytest.mark.parametrize("answer", ANSWERS)
def test_every_reply_round_trips(answer):
    assert read_reply(reply(NAME, COMMIT, answer), ASK) == answer


def test_a_reply_holds_only_its_answers_own_field():
    form = json.loads(reply(NAME, COMMIT, SpecFormAnswer(SpecFormRead.FORM, form=SpecForm.CARET)))
    assert form == {"name": NAME, "commit": COMMIT, "answer": "form", "form": "^"}
    refused = json.loads(
        reply(NAME, COMMIT, SpecFormAnswer(SpecFormRead.REFUSED, refusal=Refusal.HAS_WORKSPACES))
    )
    assert refused == {
        "name": NAME,
        "commit": COMMIT,
        "answer": "refused",
        "refusal": Refusal.HAS_WORKSPACES.value,
    }
    none = json.loads(reply(NAME, COMMIT, SpecFormAnswer(SpecFormRead.NO_MANIFEST)))
    assert none == {"name": NAME, "commit": COMMIT, "answer": "no manifest"}


def test_a_reply_for_anything_but_an_answer_is_refused():
    with pytest.raises(ValueError):
        reply(NAME, COMMIT, NOT_AN_ANSWER)


def test_reading_a_reply_against_a_bad_ask_is_refused():
    with pytest.raises(ValueError):
        read_reply(reply(NAME, COMMIT, ANSWERS[0]), "{}")


def test_a_reply_for_another_commit_is_couldnt_check():
    with pytest.raises(CouldntCheck):
        read_reply(reply(NAME, OTHER_COMMIT, ANSWERS[0]), ASK)
