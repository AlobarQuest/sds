"""Rule 21, at the door for a secret to rotate: the Warden's ask can be sent again, and starts
nothing more. It's answered only by a rotation whose new value comes after the ask."""

import pytest

from sds.identity_and_secrets.rotation_call import Step
from sds.identity_and_secrets.rotation_record import is_a_switch
from sds.intake.answers import Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Closed, WhyRotate
from sds.orchestrator.stages import Stage
from tests.intake.rotation.conftest import A_MINUTE
from tests.members_and_directives.rotation.conftest import NOW, WARDEN

LATER = NOW + A_MINUTE


def closed(flow):
    """The Warden closes the work where it stands."""
    place = flow.stands
    flow.record.add(Closed(work=flow.work, stage=place.stage, round=place.round, by=WARDEN, at=NOW))


def switches(flow):
    """Each ask for the work's switch."""
    return [each for each in flow.of(Called) if is_a_switch(each.call)]


def test_rule_21_the_same_ask_finds_its_own_work_whether_open_or_ended(flow, ask):
    flow.work = ask().work
    assert ask(at=LATER, by="another made-up Warden").work == flow.work
    assert flow.run().kind is StepKind.FINISHED
    before = len(flow.record.kept)

    again = ask(at=LATER)

    assert (again.work, len(flow.record.kept)) == (flow.work, before)


def test_rule_21_the_same_ask_finds_its_own_work_once_its_closed(flow, ask):
    flow.work = ask().work
    flow.step()
    closed(flow)

    assert ask(at=LATER).work == flow.work


def test_rule_21_the_same_ask_finds_its_own_work_before_another_that_would_answer_it(flow, ask):
    flow.work = own = ask().work
    flow.step()
    closed(flow)
    assert flow.report(WhyRotate.EXPOSED).work != own

    assert ask(at=LATER).work == own


def test_rule_21_another_ask_after_a_rotation_ended_starts_another(flow, ask):
    flow.work = ask().work
    assert flow.run().kind is StepKind.FINISHED

    assert ask(LATER).work != flow.work


@pytest.mark.parametrize("why", [WhyRotate.EXPOSED, WhyRotate.PAST_ITS_AGE])
def test_rule_21_an_open_rotation_before_its_switch_answers_the_ask(flow, ask, why):
    flow.report(why)
    flow.run_to(Stage.RELEASE)

    assert ask(LATER).work == flow.work
    assert flow.record.works() == (flow.work,)


def test_rule_21_an_open_rotation_that_asked_for_its_switch_doesnt_answer_the_ask(flow, ask):
    flow.report(WhyRotate.PAST_ITS_AGE)
    flow.step_until(lambda: flow.asked_for(Step.SWITCH))

    own = ask(LATER)

    assert own.taken is Taken.STORED and flow.record.works() == (flow.work, own.work)


@pytest.mark.parametrize("ends", [False, True], ids=["still open", "ended"])
def test_rule_21_a_switch_first_asked_for_before_the_ask_doesnt_answer_it(flow, ask, ends):
    """A switch asked for again may only confirm the value the first one put in place."""
    flow.report(WhyRotate.PAST_ITS_AGE)
    flow.step_until(lambda: flow.asked_for(Step.SWITCH))
    flow.world.vault.fail.add("read")
    flow.step()
    flow.world.vault.fail.clear()
    flow.now = LATER + A_MINUTE
    flow.step_until(lambda: len(switches(flow)) == 2)
    if ends:
        assert flow.run().kind is StepKind.FINISHED

    assert ask(LATER, at=flow.now).work != flow.work


@pytest.mark.parametrize("ends", [False, True], ids=["still open", "ended"])
def test_rule_21_a_rotation_that_switched_since_the_ask_answers_it_sent_again(flow, ask, ends):
    """The one that answered an ask at first is still its answer when the ask is sent again."""
    flow.report(WhyRotate.PAST_ITS_AGE)
    assert ask().work == flow.work
    flow.now = LATER
    flow.step_until(lambda: flow.asked_for(Step.SWITCH))
    if ends:
        assert flow.run().kind is StepKind.FINISHED

    assert ask(at=LATER + A_MINUTE).work == flow.work


def test_rule_21_one_that_ended_without_rotating_doesnt_answer_an_ask(flow, ask):
    flow.report(WhyRotate.PAST_ITS_AGE)
    flow.step()
    closed(flow)

    assert ask(LATER).work != flow.work
