"""Rule 21, the deploy ask's part: asking again does no harm.

Asking again for the same name and commit deploys the same commit, so each ask sends its own POST
and each is answered started; there's no "already running" answer. The caller reads the placed
credential once for each ask and keeps no copy between asks. A deploy waits longer than the
caller's own timeout, since the landlord may build the app's image first.
"""

from sds.identity_and_secrets.landlord import LandlordCaller
from sds.identity_and_secrets.landlord_deploy import DEPLOY_TIMEOUT, Deploy
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import (
    HOST,
    MERGED,
    RESOURCE_NAME,
    TIMEOUT,
    to_the_landlord,
)


def test_rule_21_asking_twice_sends_two_posts_each_answered_started(deploy, landlord):
    first, second = deploy(), deploy()
    assert [sent.method for sent in landlord.sent] == ["POST", "POST"]
    assert landlord.sent[0].json == landlord.sent[1].json
    for answer in (first, second):
        assert answer.answer is Deploy.STARTED
        assert (answer.resource, answer.commit) == (RESOURCE_NAME, MERGED)


def test_rule_21_the_placed_credential_is_read_once_for_each_ask(deploy, placed):
    deploy()
    assert placed.reads == 1
    deploy()
    assert placed.reads == 2


def test_rule_21_an_ask_after_one_that_got_no_answer_is_sent_again(deploy, landlord):
    landlord.raises = TimeoutError("timed out")
    assert deploy().answer is Deploy.COULDNT_CHECK
    landlord.raises = None
    assert deploy().answer is Deploy.STARTED
    assert len(landlord.sent) == 2


def test_rule_21_the_caller_holds_no_secrets_value_after_a_deploy(caller, deploy):
    deploy()
    assert not any(isinstance(held, SecretValue) for held in vars(caller).values())


def test_rule_21_a_deploy_waits_for_its_own_time_limit_and_a_set_for_the_callers(placed):
    waited = []

    def sender(method, url, headers, body, timeout, largest_body=None):
        waited.append(timeout)
        raise TimeoutError("timed out")

    caller = LandlordCaller(HOST, placed, to_the_landlord(sender), timeout=TIMEOUT)
    caller.deploy(RESOURCE_NAME, MERGED)
    assert waited == [DEPLOY_TIMEOUT]
    assert DEPLOY_TIMEOUT > TIMEOUT
