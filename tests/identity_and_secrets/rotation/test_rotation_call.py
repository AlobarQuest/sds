"""A rotation's step as a call: the ask, and the strict read of the reply (rule 30)."""

import json

import pytest

from sds.identity_and_secrets.rotation_call import (
    Outcome,
    Step,
    Why,
    ask,
    asked,
    done,
    not_done,
    read_reply,
    reply,
)

SECRET = "change_manager_credential"


def test_an_ask_reads_back_as_what_it_names():
    assert asked(ask(Step.MAKE, SECRET)) == (Step.MAKE, SECRET, None)
    assert asked(ask(Step.SWITCH, SECRET, "an-id")) == (Step.SWITCH, SECRET, "an-id")


@pytest.mark.parametrize(
    ("step", "temporary"), [(Step.MAKE, "an-id"), (Step.CHECK, None), (Step.DELETE, " ")]
)
def test_an_ask_names_a_temporary_after_make_and_only_then(step, temporary):
    with pytest.raises(ValueError, match="temporary"):
        ask(step, SECRET, temporary)


@pytest.mark.parametrize(
    "text", ["{}", "not json", json.dumps({"rotation": "made-up", "secret": SECRET})]
)
def test_an_ask_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        asked(text)
    assert text not in str(refused.value)


@pytest.mark.parametrize(
    ("step", "temporary", "answer"),
    [
        (Step.MAKE, None, done("an-id")),
        (Step.MAKE, None, not_done(Outcome.REFUSED, Why.STORE_REFUSED)),
        (Step.SWITCH, "an-id", done()),
        (Step.SWITCH, "an-id", not_done(Outcome.NOT_PUT_BACK, Why.NOT_HEALTHY)),
        (Step.CONFIRM, "an-id", not_done(Outcome.FAILED, Why.NOT_HEALTHY)),
    ],
)
def test_a_reply_reads_back_as_its_answer(step, temporary, answer):
    assert read_reply(step, SECRET, temporary, reply(step, SECRET, temporary, answer)) == answer


@pytest.mark.parametrize(
    ("step", "temporary", "text"),
    [
        (Step.MAKE, None, "not json"),
        (Step.MAKE, None, reply(Step.MAKE, "another_secret", None, done("an-id"))),
        (Step.CHECK, "an-id", reply(Step.CHECK, SECRET, "another-id", done())),
        (Step.CHECK, "an-id", reply(Step.SWITCH, SECRET, "an-id", done())),
        (
            Step.CHECK,
            "an-id",
            reply(Step.CHECK, SECRET, "an-id", not_done(Outcome.NOT_PUT_BACK, Why.NOT_HEALTHY)),
        ),
        (
            Step.MAKE,
            None,
            json.dumps({"rotation": Step.MAKE.value, "secret": SECRET, "outcome": "done"}),
        ),
        (
            Step.CONFIRM,
            "an-id",
            json.dumps(
                {
                    "rotation": Step.CONFIRM.value,
                    "secret": SECRET,
                    "temporary": "an-id",
                    "outcome": "failed",
                    "why": "a made-up reason",
                }
            ),
        ),
    ],
)
def test_a_reply_that_isnt_exactly_the_asks_couldnt_check(step, temporary, text):
    answer = read_reply(step, SECRET, temporary, text)

    assert (answer.outcome, answer.why) == (Outcome.COULDNT_CHECK, Why.UNREADABLE)
