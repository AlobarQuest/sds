"""Rule 21, the launch asks' part: asking again does no harm.

Asking again to start the same work, round, and number answers the same launch while it stands, and
ended once it's removed, so a retry never starts a second launch. Asking again to remove a launch
answers already gone. Each ask sends its own POST, and the caller reads the placed credential once
for each ask and keeps it between none. A start alone waits longer than the caller's own timeout.
"""

from sds.identity_and_secrets.landlord import LandlordCaller
from sds.identity_and_secrets.landlord_launch import START_TIMEOUT, Remove, Start
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import HOST, NOW, TIMEOUT, to_the_landlord
from tests.identity_and_secrets.landlord.launch.conftest import EXPIRY, LAUNCH, START


def test_rule_21_starting_twice_answers_the_same_launch_both_times(start, landlord):
    first, second = start(), start()
    assert [sent.method for sent in landlord.sent] == ["POST", "POST"]
    assert landlord.sent[0].json == landlord.sent[1].json
    for answer in (first, second):
        assert answer.answer is Start.STARTED
        assert (answer.launch, answer.expires_at) == (LAUNCH, EXPIRY)


def test_rule_21_starting_again_after_the_remove_is_ended_never_a_new_launch(
    started, start, remove
):
    assert remove().answer is Remove.REMOVED
    again = start()
    assert again.answer is Start.ENDED
    assert again.launch is None


def test_rule_21_removing_twice_is_removed_then_already_gone(started, remove, landlord):
    first, second = remove(), remove()
    assert (first.answer, second.answer) == (Remove.REMOVED, Remove.ALREADY_GONE)
    assert first.launch == second.launch == LAUNCH
    assert landlord.sent[-1].json == landlord.sent[-2].json


def test_rule_21_the_placed_credential_is_read_once_for_each_ask(start, remove, placed):
    start()
    assert placed.reads == 1
    start()
    assert placed.reads == 2
    remove()
    assert placed.reads == 3
    remove()
    assert placed.reads == 4


def test_rule_21_an_ask_after_one_that_got_no_answer_is_sent_again(start, remove, landlord):
    landlord.raises = TimeoutError("timed out")
    assert start().answer is Start.COULDNT_CHECK
    assert remove().answer is Remove.COULDNT_CHECK
    landlord.raises = None
    assert start().answer is Start.STARTED
    assert remove().answer is Remove.REMOVED
    assert len(landlord.sent) == 4


def test_rule_21_the_caller_holds_no_credential_after_either_ask(caller, started, remove):
    remove()
    assert not any(isinstance(each, SecretValue) for each in vars(caller).values())


def test_rule_21_a_start_waits_for_its_own_time_limit_and_a_remove_for_the_callers(placed):
    waited = []

    def sender(method, url, headers, body, timeout, largest_body=None):
        waited.append(timeout)
        raise TimeoutError("timed out")

    caller = LandlordCaller(HOST, placed, to_the_landlord(sender), timeout=TIMEOUT)
    caller.start_launch(**START, now=NOW)
    caller.remove_launch(LAUNCH)
    assert waited == [START_TIMEOUT, TIMEOUT]
    assert START_TIMEOUT > TIMEOUT
