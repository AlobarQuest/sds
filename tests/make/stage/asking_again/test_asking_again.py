"""Each of Make's calls the module itself couldn't check is asked again, with the same ask, under
the next try's name, up to three tries (rule 21); after the last, the stage raises
`CouldntCheckError`, so the work waits at Make until its time limit raises it. A reply that can't be
read is couldn't check, as the head read's has no refusal. A run, or a round's write, still running
is asked again under a name that counts its asks, and never uses up a try."""

import pytest

from sds.make.errors import CouldntCheckError
from sds.orchestrator.entries import Outcome
from tests.make.stage.conftest import (
    CLOSE,
    CLOSE_ANSWERS,
    FORM_ANSWERS,
    HEAD_COULDNT,
    HEAD_READ,
    INSTALL,
    RUN_ANSWERS,
    SPEC_FORM,
    START_ANSWERS,
    START_CALL,
    WRITE,
    WRITE_ANSWERS,
    AtMake,
    asked_again,
    close_reply,
    form_reply,
    head_reply,
    run_reply,
    start_reply,
    try_of,
    write_reply,
)

UNREAD = "not one of the call's replies"
COULDNT = {
    HEAD_READ: (lambda at: at, HEAD_COULDNT),
    SPEC_FORM: (AtMake.to_the_spec_form, form_reply(FORM_ANSWERS["couldn't check"])),
    START_CALL: (AtMake.to_the_start, start_reply(START_ANSWERS["couldn't check"])),
    INSTALL: (AtMake.to_the_install, run_reply(RUN_ANSWERS["couldn't check"])),
    CLOSE: (AtMake.to_the_close, close_reply(CLOSE_ANSWERS["couldn't check"])),
    WRITE: (AtMake.to_the_write, write_reply(WRITE_ANSWERS["couldn't check"])),
}


def at_the(name):
    to, _ = COULDNT[name]
    return to(AtMake())


@pytest.mark.parametrize("name", list(COULDNT))
@pytest.mark.parametrize("reply", ["couldn't check", "unread"])
def test_each_call_is_asked_again_with_the_same_ask_up_to_three_tries(name, reply):
    at = at_the(name)
    first = at.call()
    data = COULDNT[name][1] if reply == "couldn't check" else UNREAD
    for number in (2, 3):
        at.reply(try_of(name, number - 1), data)
        again = at.call()
        assert again.name == try_of(name, number)
        assert (again.ask, again.module, again.may_act_on) == (
            first.ask,
            first.module,
            first.may_act_on,
        )
    at.reply(try_of(name, 3), data)
    at.raised(CouldntCheckError)


READ = {
    HEAD_READ: (head_reply(), SPEC_FORM),
    SPEC_FORM: (form_reply(), START_CALL),
    START_CALL: (start_reply(), INSTALL),
    CLOSE: (close_reply(), WRITE),
}


@pytest.mark.parametrize("name", list(READ))
def test_a_reply_after_a_couldnt_check_try_is_read(name):
    at = at_the(name)
    at.reply(name, COULDNT[name][1])
    data, next_call = READ[name]
    at.reply(try_of(name, 2), data)
    assert at.call().name == next_call


def test_an_install_after_a_couldnt_check_try_is_read():
    at = at_the(INSTALL).reply(INSTALL, COULDNT[INSTALL][1])
    at.reply(try_of(INSTALL, 2), run_reply(RUN_ANSWERS["failed"]))
    returned = at.run()
    assert (returned.outcome, returned.stuck_on) == (Outcome.STUCK, try_of(INSTALL, 2))


def test_a_running_run_is_asked_again_under_a_name_that_counts_its_asks():
    at = AtMake().to_the_install()
    first = at.call()
    at.reply(INSTALL, run_reply(RUN_ANSWERS["running"]))
    again = at.call()
    assert again.name == asked_again(INSTALL, 2)
    assert (again.ask, again.module, again.may_act_on) == (
        first.ask,
        first.module,
        first.may_act_on,
    )


def test_a_running_run_never_uses_up_a_try():
    at = AtMake().to_the_install()
    for number in range(1, 6):
        at.reply(asked_again(INSTALL, number), run_reply(RUN_ANSWERS["running"]))
    assert at.call().name == asked_again(INSTALL, 6)


def test_each_ask_of_a_running_run_has_three_tries_of_its_own():
    at = AtMake().to_the_install()
    couldnt = run_reply(RUN_ANSWERS["couldn't check"])
    at.reply(INSTALL, couldnt).reply(try_of(INSTALL, 2), run_reply(RUN_ANSWERS["running"]))
    second = asked_again(INSTALL, 2)
    assert at.call().name == second
    at.reply(second, couldnt).reply(try_of(second, 2), couldnt)
    assert at.call().name == try_of(second, 3)
    at.reply(try_of(second, 3), couldnt)
    at.raised(CouldntCheckError)


def test_a_finished_reply_after_running_ones_is_read():
    at = AtMake().to_the_install()
    at.reply(INSTALL, run_reply(RUN_ANSWERS["running"]))
    at.reply(asked_again(INSTALL, 2), run_reply(RUN_ANSWERS["running"]))
    at.reply(asked_again(INSTALL, 3), run_reply(RUN_ANSWERS["timed out"]))
    returned = at.run()
    assert (returned.outcome, returned.stuck_on) == (Outcome.STUCK, asked_again(INSTALL, 3))


def test_a_running_write_is_asked_again_under_a_name_that_counts_its_asks():
    at = AtMake().to_the_write()
    first = at.call()
    for number in range(1, 6):
        at.reply(asked_again(WRITE, number), write_reply(WRITE_ANSWERS["running"]))
        again = at.call()
        assert again.name == asked_again(WRITE, number + 1)
        assert (again.ask, again.module, again.may_act_on) == (
            first.ask,
            first.module,
            first.may_act_on,
        )


def test_each_ask_of_a_running_write_has_three_tries_of_its_own():
    at = AtMake().to_the_write()
    couldnt = write_reply(WRITE_ANSWERS["couldn't check"])
    at.reply(WRITE, couldnt).reply(try_of(WRITE, 2), write_reply(WRITE_ANSWERS["running"]))
    second = asked_again(WRITE, 2)
    at.reply(second, couldnt).reply(try_of(second, 2), couldnt)
    assert at.call().name == try_of(second, 3)
    at.reply(try_of(second, 3), couldnt)
    at.raised(CouldntCheckError)


def test_a_written_reply_after_running_ones_is_made_on_the_later_ask():
    at = AtMake().to_the_write().reply(WRITE, write_reply(WRITE_ANSWERS["running"]))
    at.reply(asked_again(WRITE, 2), write_reply())
    returned = at.run()
    assert returned.outcome is Outcome.MADE
    assert returned.made is not None
    assert returned.made.reply == asked_again(WRITE, 2)
