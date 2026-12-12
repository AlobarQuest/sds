"""Rule 21, the run and close asks' part: asking again does no harm.

The landlord runs a launch's step once, so asking again for the same launch and step answers that
one run and never runs it a second time. Asking again to close a launch's network answers closed
again. Each ask sends its own POST, and the caller reads the placed credential once for each ask
and keeps it between none.
"""

import pytest

from sds.identity_and_secrets.landlord_launch_run import (
    RUNNING_STATUS,
    Close,
    Network,
    Run,
)
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH
from tests.identity_and_secrets.landlord.launch_run.conftest import STEP, finished_body

pytestmark = pytest.mark.usefixtures("launched")


def test_rule_21_asking_twice_for_the_same_step_answers_the_one_run(run, landlord):
    first, second = run(), run()
    runs = [sent for sent in landlord.sent if sent.path.endswith("/run")]
    assert len(runs) == 2
    assert runs[0].json == runs[1].json
    assert first == second
    assert first.answer is Run.FINISHED
    assert list(landlord.runs) == [(LAUNCH, STEP)]


def test_rule_21_a_step_asked_again_is_never_run_a_second_time(run, close, landlord):
    first = run()
    close()
    again = run()
    assert again == first
    assert again.network is Network.OPEN
    assert len(landlord.runs) == 1


def test_rule_21_a_step_still_running_is_asked_again_and_answers_its_run(run, landlord):
    landlord.answer(reply(RUNNING_STATUS, {"launch": LAUNCH, "step": STEP}))
    assert run().answer is Run.RUNNING
    landlord.answer(reply(200, finished_body()))
    assert run().answer is Run.FINISHED


def test_rule_21_closing_twice_answers_closed_both_times(close, landlord):
    first, second = close(), close()
    assert first.answer is second.answer is Close.CLOSED
    assert landlord.sent[-1].json == landlord.sent[-2].json
    assert landlord.closed == {LAUNCH}


def test_rule_21_the_placed_credential_is_read_once_for_each_ask(run, close, placed):
    before = placed.reads
    run()
    assert placed.reads == before + 1
    run()
    assert placed.reads == before + 2
    close()
    assert placed.reads == before + 3
    close()
    assert placed.reads == before + 4


def test_rule_21_an_ask_after_one_that_got_no_answer_is_sent_again(run, close, landlord):
    landlord.raises = TimeoutError("timed out")
    assert run().answer is Run.COULDNT_CHECK
    assert close().answer is Close.COULDNT_CHECK
    landlord.raises = None
    assert run().answer is Run.FINISHED
    assert close().answer is Close.CLOSED


def test_rule_21_the_caller_holds_no_credential_after_either_ask(caller, run, close):
    run()
    close()
    assert not any(isinstance(each, SecretValue) for each in vars(caller).values())
