"""The onboarding command, once the client approved taking over an app that already runs: this
release doesn't do it, so it asks the landlord for nothing and records nothing as onboarded. Only a
changed takeover of the same app is proposed in its place."""

import pytest

from sds.members_and_directives.onboard import NOT_TAKEN_OVER, PROPOSED_BEFORE, Step
from sds.orchestrator.entries import Answer
from sds.record.member_parts import Onboarded
from sds.record.onboarding_in_force import in_force
from tests.members_and_directives.onboarding.conftest import (
    FOOTPRINT,
    MEMBER,
    NO_CREATES,
    WITH_ANOTHER_DATABASE,
    answer,
)
from tests.members_and_directives.onboarding.take_over.conftest import (
    APP_ID,
    TAKES_OVER,
    kept_list,
    text_of,
)

KEPT = text_of(kept_list())
OTHER_FILES = (NO_CREATES, FOOTPRINT, WITH_ANOTHER_DATABASE)


def a_changed_list():
    kept = kept_list()
    kept["list"]["domains"] = ["https://new.example.test"]
    return text_of(kept)


@pytest.fixture
def approved(run, record, landlord):
    """The client approved the takeover. The landlord's asks from then on are kept."""
    assert run(TAKES_OVER, kept=KEPT).step is Step.PROPOSED
    answer(record)
    landlord.asked.clear()


def refuses_every_other_run(run, record, landlord):
    added = list(record.kept)
    for text in OTHER_FILES:
        outcome = run(text)
        assert (outcome.step, outcome.reason) == (Step.REFUSED, NOT_TAKEN_OVER)
    assert (landlord.asked, record.kept) == ([], added)


def test_it_isnt_onboarded_and_nothing_is_asked(run, approved, record, landlord):
    for _ in range(2):
        outcome = run(TAKES_OVER, kept=KEPT)
        assert (outcome.step, outcome.reason) == (Step.REFUSED, NOT_TAKEN_OVER)
    refuses_every_other_run(run, record, landlord)
    assert Onboarded not in [type(entry) for entry in record.kept]


def test_another_apps_takeover_doesnt_replace_it(run, approved, record):
    kept = kept_list()
    kept["app"] = kept["list"]["app"]["uuid"] = "app-uuid-2"
    text = TAKES_OVER.replace(APP_ID, "app-uuid-2")
    added = len(record.kept)
    outcome = run(text, kept=text_of(kept))
    assert (outcome.step, outcome.reason) == (Step.REFUSED, NOT_TAKEN_OVER)
    assert len(record.kept) == added


@pytest.mark.parametrize("answered", [None, Answer.REFUSE, Answer.APPROVE])
def test_a_changed_list_of_the_same_app_replaces_it_and_nothing_is_ever_created(
    run, approved, record, landlord, answered
):
    assert run(TAKES_OVER, kept=a_changed_list()).step is Step.PROPOSED
    # The client's Change Manager alone, which is asked for before each first proposal.
    assert [kind for kind, _ in landlord.asked] == ["change manager"]
    landlord.asked.clear()
    if answered is not None:
        answer(record, answered)
    refuses_every_other_run(run, record, landlord)
    step = run(TAKES_OVER, kept=a_changed_list()).step
    assert step is {
        None: Step.AWAITING,
        Answer.REFUSE: Step.REFUSED_BY_THE_CLIENT,
        Answer.APPROVE: Step.REFUSED,
    }.get(answered)
    assert landlord.asked == []
    # The list approved first, once more.
    again = PROPOSED_BEFORE if answered is Answer.APPROVE else NOT_TAKEN_OVER
    assert run(TAKES_OVER, kept=KEPT).reason == again


def test_a_member_in_service_stays_as_it_is(run, record, landlord):
    run(NO_CREATES)
    answer(record)
    run(NO_CREATES)
    before = in_force(record.entries(MEMBER))
    assert before is not None
    assert run(TAKES_OVER, kept=KEPT).step is Step.PROPOSED
    answer(record)
    landlord.asked.clear()
    assert run(TAKES_OVER, kept=KEPT).reason == NOT_TAKEN_OVER
    refuses_every_other_run(run, record, landlord)
    assert in_force(record.entries(MEMBER)) == before


def test_a_refused_takeover_doesnt_stop_another_onboarding_from_being_proposed(run, record):
    run(TAKES_OVER, kept=KEPT)
    answer(record, Answer.REFUSE)
    assert run(TAKES_OVER, kept=KEPT).step is Step.REFUSED_BY_THE_CLIENT
    assert run(WITH_ANOTHER_DATABASE).step is Step.PROPOSED
    assert record.kept[-1].take_over is None
