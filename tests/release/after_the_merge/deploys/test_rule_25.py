"""Rule 25 for an app that deploys: the head read and the running-commit read may act on nothing,
the deploy may act on the work's member alone, and nothing may be deleted. A reply that acted on
anything else for its answer is refused by name."""

import pytest

from sds.orchestrator.calls import ModuleCall
from sds.release.calls import ActedOnError
from sds.release.deploy import DEPLOY, HEAD, READ
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import (
    COULDNT_DEPLOY,
    REFUSED,
    THE_PART,
    deploy_reply,
    head_reply,
    headed,
    merged,
    running_reply,
    started,
)
from tests.release.conftest import MEMBER, OTHER_MEMBER, WORK


def call_of(at):
    call = run_with(at, THE_PART).call
    assert type(call) is ModuleCall
    return call


@pytest.mark.parametrize("at", [merged, started], ids=["the head read", "the running-commit read"])
def test_rule_25_the_reads_may_act_on_nothing_and_delete_nothing(at):
    call = call_of(at())
    assert (call.may_act_on, call.may_delete) == ((), ())


def test_rule_25_the_deploy_may_act_on_the_works_member_alone_and_delete_nothing():
    call = call_of(headed())
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


ACTED_ON_WRONGLY = {
    "a head read that acted on the member": (merged, HEAD, lambda: head_reply(acted_on=(MEMBER,))),
    "a started that acted on nothing": (headed, DEPLOY, lambda: deploy_reply(acted_on=())),
    "a started that acted on another member": (
        headed,
        DEPLOY,
        lambda: deploy_reply(acted_on=(OTHER_MEMBER,)),
    ),
    "a refused that acted on the member": (
        headed,
        DEPLOY,
        lambda: deploy_reply(REFUSED, acted_on=(MEMBER,)),
    ),
    "a couldn't check that acted on the member": (
        headed,
        DEPLOY,
        lambda: deploy_reply(COULDNT_DEPLOY, acted_on=(MEMBER,)),
    ),
    "a read that acted on the member": (
        started,
        READ,
        lambda: running_reply(acted_on=(MEMBER,)),
    ),
}


@pytest.mark.parametrize("case", ACTED_ON_WRONGLY.values(), ids=ACTED_ON_WRONGLY.keys())
def test_rule_25_a_reply_that_acted_on_what_its_answer_doesnt_is_refused(case):
    at, name, reply = case
    at = at().reply(reply(), name=name)
    with pytest.raises(ActedOnError) as raised:
        run_with(at, THE_PART)
    assert str(raised.value).startswith(f"{WORK}: ")
