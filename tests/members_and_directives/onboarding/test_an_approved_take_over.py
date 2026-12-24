"""The onboarding command, when the client approved an onboarding that takes over an app that
already runs: this release doesn't take one over, so it says so, asks the landlord for nothing, and
records nothing as onboarded."""

from dataclasses import replace

from sds.members_and_directives.onboard import NOT_TAKEN_OVER, Step
from sds.orchestrator.entries import Answer
from sds.record.member_parts import Onboarded
from sds.record.onboarding_in_force import in_force
from tests.members_and_directives.onboarding.conftest import (
    MEMBER,
    MOVED,
    NO_CREATES,
    WITH_ANOTHER_DATABASE,
    answer,
)
from tests.record.onboarding.take_over.conftest import WHOLE, proposed_of

TAKE_OVER = proposed_of(WHOLE).take_over


def proposes_a_takeover(run, record, text=NO_CREATES):
    """The onboarding `text` proposes, as if it had said what it takes over."""
    assert run(text).step is Step.PROPOSED
    record.kept[-1] = replace(record.kept[-1], take_over=TAKE_OVER)


def test_an_approved_takeover_is_refused_with_no_ask_and_nothing_onboarded(run, record, landlord):
    proposes_a_takeover(run, record)
    landlord.asked.clear()
    assert run(NO_CREATES).step is Step.AWAITING
    answer(record)
    kept = list(record.kept)
    # Whatever the file says since: another one could create an app beside the one that runs.
    for text in (NO_CREATES, NO_CREATES, WITH_ANOTHER_DATABASE):
        outcome = run(text)
        assert (outcome.step, outcome.reason) == (Step.REFUSED, NOT_TAKEN_OVER)
    assert landlord.asked == []
    assert record.kept == kept
    assert Onboarded not in [type(entry) for entry in record.kept]


def test_an_approved_takeover_leaves_the_onboarding_in_force_as_it_is(
    run, onboarded, record, landlord
):
    before = in_force(record.entries(MEMBER))
    proposes_a_takeover(run, record, MOVED)
    answer(record)
    outcome = run(MOVED)
    assert (outcome.step, outcome.reason) == (Step.REFUSED, NOT_TAKEN_OVER)
    assert landlord.asked == []
    assert in_force(record.entries(MEMBER)) == before


def test_a_refused_takeover_doesnt_stop_another_onboarding_from_being_proposed(run, record):
    proposes_a_takeover(run, record)
    answer(record, Answer.REFUSE)
    assert run(NO_CREATES).step is Step.REFUSED_BY_THE_CLIENT
    assert run(WITH_ANOTHER_DATABASE).step is Step.PROPOSED
    assert record.kept[-1].take_over is None
