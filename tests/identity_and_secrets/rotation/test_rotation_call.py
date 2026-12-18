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
    kept_asked,
    new_asked,
    not_done,
    read_reply,
    reply,
)
from sds.identity_and_secrets.values import fingerprint_of

SECRET = "change_manager_credential"
NEW = fingerprint_of("made-up-new-credential")


def test_an_ask_reads_back_as_what_it_names():
    assert asked(ask(Step.MAKE, SECRET)) == (Step.MAKE, SECRET, None)
    switch = ask(Step.SWITCH, SECRET, "an-id", NEW, "a-copy", NEW)
    assert asked(switch) == (Step.SWITCH, SECRET, "an-id")
    assert (new_asked(switch), kept_asked(switch)) == (NEW, ("a-copy", NEW))
    keep = ask(Step.KEEP, SECRET, "an-id", NEW)
    assert (asked(keep), new_asked(keep)) == ((Step.KEEP, SECRET, "an-id"), NEW)


@pytest.mark.parametrize(
    ("step", "temporary", "new"),
    [
        (Step.MAKE, "an-id", None),
        (Step.CHECK, None, None),
        (Step.DELETE, " ", None),
        (Step.SWITCH, "an-id", None),
        (Step.CHECK, "an-id", NEW),
    ],
)
def test_an_ask_names_a_temporary_after_make_and_the_new_value_at_the_switch_alone(
    step, temporary, new
):
    with pytest.raises(ValueError, match="temporary"):
        ask(step, SECRET, temporary, new)


def test_only_a_switchs_ask_names_the_new_value():
    with pytest.raises(ValueError, match="rotation's step"):
        new_asked(ask(Step.CHECK, SECRET, "an-id"))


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
        (Step.MAKE, None, done("an-id", NEW)),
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
        (Step.MAKE, None, reply(Step.MAKE, "another_secret", None, done("an-id", NEW))),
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
            Step.MAKE,
            None,
            json.dumps(
                {
                    "rotation": Step.MAKE.value,
                    "secret": SECRET,
                    "outcome": "done",
                    "temporary": "an-id",
                    "new": "not a fingerprint",
                }
            ),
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
