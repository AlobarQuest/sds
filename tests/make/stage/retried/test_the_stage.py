"""The Warden's retry at Make starts a new launch (D-165): the launch's number is the count of the
retries at Make in this round that name no stop, plus one. A retry asks again from the step whose
call it names (D-158): one that names the install, the close, or the round's write, or any ask of
them, starts a new launch at the head already read, and the close and the write that follow are of
that launch; one that names the head read or the spec form reads the head again. Each call asked
again has a name that counts the retries, so no reply to a call made before the retry is read."""

from dataclasses import replace

import pytest

from sds.identity_and_secrets import launch_call, launch_run_call
from sds.modules.github import round_write_call
from sds.orchestrator.entries import Retried
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import retry_count
from tests.make.stage.conftest import (
    CLOSE,
    CLOSE_ANSWERS,
    FORM_ANSWERS,
    HEAD_COULDNT,
    HEAD_READ,
    INSTALL,
    OTHER_HEAD,
    OTHER_LAUNCH,
    RUN_ANSWERS,
    SPEC_FORM,
    START_CALL,
    STARTED,
    WARDEN,
    WORK,
    WRITE,
    WRITE_ANSWERS,
    AtMake,
    after_retry,
    asked_again,
    close_reply,
    form_reply,
    head_reply,
    round_asked,
    run_asked,
    run_reply,
    start_asked,
    start_reply,
    try_of,
    write_reply,
)
from tests.orchestrator.conftest import START

FAILED = run_reply(RUN_ANSWERS["failed"])


def failed_install():
    return AtMake().to_the_install().reply(INSTALL, FAILED)


@pytest.mark.parametrize(
    "named",
    [INSTALL, try_of(INSTALL, 2), asked_again(INSTALL, 3), try_of(asked_again(INSTALL, 2), 3)],
)
def test_a_retry_of_the_install_starts_launch_two_at_the_head_already_read(named):
    at = AtMake().to_the_install()
    at.reply(named, FAILED).retry(named)
    call = at.call()
    assert call.name == after_retry(START_CALL, 1)
    assert launch_call.start_asked(call.ask) == start_asked(number=2)


def test_after_the_retry_the_install_runs_in_the_new_launch_under_a_new_name():
    at = failed_install().retry(INSTALL)
    new_launch = replace(STARTED, launch=OTHER_LAUNCH)
    at.reply(after_retry(START_CALL, 1), start_reply(new_launch, number=2))
    call = at.call()
    assert call.name == after_retry(INSTALL, 1)
    assert launch_run_call.run_asked(call.ask) == run_asked(launch=OTHER_LAUNCH)


@pytest.mark.parametrize("stuck_on", [SPEC_FORM, HEAD_READ])
def test_a_retry_of_the_spec_form_or_the_head_reads_the_head_again(stuck_on):
    at = AtMake()
    if stuck_on == SPEC_FORM:
        at.to_the_spec_form().reply(SPEC_FORM, form_reply(FORM_ANSWERS["no manifest"]))
    else:
        for number in (1, 2, 3):
            at.reply(try_of(HEAD_READ, number), HEAD_COULDNT)
        stuck_on = try_of(HEAD_READ, 3)
    at.retry(stuck_on)
    assert at.call().name == after_retry(HEAD_READ, 1)
    at.reply(after_retry(HEAD_READ, 1), head_reply(OTHER_HEAD))
    at.reply(after_retry(SPEC_FORM, 1), form_reply(head=OTHER_HEAD))
    call = at.call()
    assert call.name == after_retry(START_CALL, 1)
    assert launch_call.start_asked(call.ask) == start_asked(number=2, head=OTHER_HEAD)


def test_a_second_retry_starts_launch_three():
    at = failed_install().retry(INSTALL)
    at.reply(after_retry(START_CALL, 1), start_reply(number=2))
    at.reply(after_retry(INSTALL, 1), FAILED).retry(after_retry(INSTALL, 1))
    call = at.call()
    assert call.name == after_retry(START_CALL, 2)
    assert launch_call.start_asked(call.ask).number == 3


def test_the_count_of_retries_ignores_one_that_names_a_stop():
    """At Make no retry names a stop, so the count's own rule is shown where one does."""
    here = {"work": WORK, "stage": Stage.WATCH_AND_REPORT, "round": 1, "by": WARDEN, "at": START}
    retries = (Retried(**here, call_name=""), Retried(**here, call_name=INSTALL))
    assert retry_count(Given(WORK, Stage.WATCH_AND_REPORT, 1, retries)) == 1


def test_each_retry_at_make_counts():
    at = failed_install().retry(INSTALL)
    at.reply(after_retry(START_CALL, 1), start_reply(number=2))
    at.reply(after_retry(INSTALL, 1), FAILED).retry(after_retry(INSTALL, 1))
    assert retry_count(at.given()) == 2


def test_with_no_retry_the_count_is_0(at_make):
    assert retry_count(at_make.given()) == 0


def stuck_after_the_install(named):
    """Work stuck on the call `named`: the close, the write, or the write's second ask."""
    if named == CLOSE:
        return AtMake().to_the_close().reply(CLOSE, close_reply(CLOSE_ANSWERS["gone"]))
    at = AtMake().to_the_write()
    if named == WRITE:
        return at.reply(WRITE, write_reply(WRITE_ANSWERS["unwritable"]))
    at.reply(WRITE, write_reply(WRITE_ANSWERS["running"]))
    return at.reply(named, write_reply(WRITE_ANSWERS["gone"]))


@pytest.mark.parametrize("named", [CLOSE, WRITE, asked_again(WRITE, 2)])
def test_a_retry_of_the_close_or_the_write_starts_a_new_launch_through_to_the_write(named):
    at = stuck_after_the_install(named).retry(named)
    call = at.call()
    assert call.name == after_retry(START_CALL, 1)
    assert launch_call.start_asked(call.ask) == start_asked(number=2)
    new_launch = replace(STARTED, launch=OTHER_LAUNCH)
    at.reply(call.name, start_reply(new_launch, number=2))
    at.reply(after_retry(INSTALL, 1), run_reply(RUN_ANSWERS["installed"], launch=OTHER_LAUNCH))
    close = at.call()
    assert close.name == after_retry(CLOSE, 1)
    assert launch_run_call.close_asked(close.ask) == OTHER_LAUNCH
    at.reply(close.name, close_reply(launch=OTHER_LAUNCH))
    write = at.call()
    assert write.name == after_retry(WRITE, 1)
    assert round_write_call.asked(write.ask) == round_asked(launch=OTHER_LAUNCH)
