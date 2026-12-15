"""Rule 21, the write ask's part: asking again does no harm.

A launch's steps are one sequence, shared by its runs and its writes, and the landlord does each
step once. Asking again for the same launch and step sends the same body and answers that one act;
it never writes again, so a later write can't be undone by an earlier one asked again. Each ask
sends its own POST and reads the placed credential once; the caller keeps nothing between asks.
"""

import pytest

from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS, Run
from sds.identity_and_secrets.landlord_launch_write import Write, WriteAnswer
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH
from tests.identity_and_secrets.landlord.launch_write.conftest import STEP, written_body

pytestmark = pytest.mark.usefixtures("launched")


def test_rule_21_asking_twice_for_the_same_step_sends_the_same_body_and_answers_the_same(
    write, landlord
):
    first, second = write(), write()
    writes = [sent for sent in landlord.sent if sent.path.endswith("/write")]
    assert len(writes) == 2
    assert writes[0].body == writes[1].body
    assert first == second == WriteAnswer(Write.WRITTEN)
    assert list(landlord.writes) == [(LAUNCH, STEP)]


def test_rule_21_the_placed_credential_is_read_once_for_each_ask(write, placed):
    before = placed.reads
    write()
    assert placed.reads == before + 1
    write()
    assert placed.reads == before + 2


def test_rule_21_a_step_still_running_is_asked_again_and_written(write, landlord):
    landlord.answer(reply(RUNNING_STATUS, {"launch": LAUNCH, "step": STEP}))
    assert write().answer is Write.RUNNING
    landlord.answer(reply(200, written_body()))
    assert write().answer is Write.WRITTEN


def test_rule_21_an_ask_after_one_that_got_no_answer_is_sent_again(write, landlord):
    landlord.raises = TimeoutError("timed out")
    assert write().answer is Write.COULDNT_CHECK
    landlord.raises = None
    assert write().answer is Write.WRITTEN


def test_rule_21_the_caller_holds_no_credential_after_a_write(caller, write):
    write()
    assert not any(isinstance(each, SecretValue) for each in vars(caller).values())


def test_rule_21_a_run_and_a_write_never_share_a_step(write, caller, landlord):
    run = {"launch": LAUNCH, "command": ["make", "test"], "time_limit_s": 60}
    assert caller.run_in_launch(**run, step=STEP).answer is Run.FINISHED
    assert write().answer is Write.COULDNT_CHECK
    assert landlord.writes == {}
    assert write(step=STEP + 1).answer is Write.WRITTEN
    assert caller.run_in_launch(**run, step=STEP + 1).answer is Run.COULDNT_CHECK
    assert list(landlord.runs) == [(LAUNCH, STEP)]
