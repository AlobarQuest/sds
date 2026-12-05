"""Rule 25 at Release: the write acts only on the work's own member, which its first entry names.
The call says so, the contract accepts it for that member and refuses it for another, and a reply
that acted on anything else is refused."""

from dataclasses import replace

import pytest

from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.kind_of_work import Door
from sds.orchestrator.stage_contract import contract_problems
from sds.release.stage import ActedOnError
from tests.release.conftest import (
    ANSWERS,
    MEMBER,
    OTHER_MEMBER,
    AtRelease,
    first_entry,
    put_reply,
)

HOLDS_A_COMMIT = ("done", "already there")
NOT_ACTING = tuple(name for name in ANSWERS if name not in HOLDS_A_COMMIT)


@pytest.mark.parametrize("door", list(Door))
def test_rule_25_the_write_may_act_on_the_works_member_and_delete_nothing(door):
    returned = AtRelease(door=door).run()
    assert isinstance(returned.call, ModuleCall)
    assert (returned.call.may_act_on, returned.call.may_delete) == ((MEMBER,), ())


@pytest.mark.parametrize("door", list(Door))
def test_rule_25_the_call_passes_the_contract_for_the_works_own_member(door):
    at_release = AtRelease(door=door)
    assert contract_problems(at_release.given(), at_release.run()) == ()


def test_rule_25_the_call_names_whichever_member_the_work_names():
    at_release = AtRelease(first=first_entry(Door.SOMEONE_ASKED, OTHER_MEMBER))
    returned = at_release.run()
    assert isinstance(returned.call, ModuleCall)
    assert returned.call.may_act_on == (OTHER_MEMBER,)
    assert contract_problems(at_release.given(), returned) == ()


def test_rule_25_the_call_fails_the_contract_for_another_member(at_release):
    returned = at_release.run()
    assert returned.call is not None
    other = replace(returned, call=replace(returned.call, may_act_on=(OTHER_MEMBER,)))
    assert contract_problems(at_release.given(), other) == (
        "its module may act on something the work doesn't name",
    )


@pytest.mark.parametrize("name", HOLDS_A_COMMIT)
@pytest.mark.parametrize(
    "acted_on", [(), (OTHER_MEMBER,), (MEMBER, OTHER_MEMBER), (MEMBER, MEMBER)]
)
def test_rule_25_a_merge_that_landed_acted_on_the_member_alone(name, acted_on):
    reply = put_reply(ANSWERS[name], acted_on=acted_on)
    AtRelease().reply(reply).raised(ActedOnError)


@pytest.mark.parametrize("name", NOT_ACTING)
@pytest.mark.parametrize("acted_on", [(MEMBER,), (OTHER_MEMBER,)])
def test_rule_25_a_write_that_didnt_land_acted_on_nothing(name, acted_on):
    reply = put_reply(ANSWERS[name], acted_on=acted_on)
    AtRelease().reply(reply).raised(ActedOnError)


def test_rule_25_a_reply_that_acted_on_another_member_stops_the_work(releasing):
    releasing.acted_on = (OTHER_MEMBER,)
    flow = releasing.to_release()
    flow.step()
    assert flow.step().kind is StepKind.STOPPED
    assert releasing.replies() == []


def test_rule_25_the_module_is_told_it_may_act_on_the_member(releasing):
    releasing.to_the_reply()
    [placed] = releasing.flow.module.placed
    assert (placed.call.may_act_on, placed.call.may_delete) == ((MEMBER,), ())
