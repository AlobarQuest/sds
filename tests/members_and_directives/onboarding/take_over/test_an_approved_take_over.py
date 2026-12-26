"""The onboarding command, once the client approved taking over an app that already runs: it gives
the approval that the landlord's move reads, and onboards the member once the move is shown. Any
other run is refused, but for a changed takeover of the same app, which is proposed in its place."""

import json

import pytest

from sds.members_and_directives.onboard import (
    ANOTHER_THAN_APPROVED,
    NOT_PROPOSED_LAST,
    PROPOSED_BEFORE,
    Step,
)
from sds.members_and_directives.readiness import ReadyFor
from sds.orchestrator.entries import Answer
from sds.record.member_parts import Onboarded
from sds.record.onboarding_in_force import in_force
from tests.members_and_directives.onboarding.conftest import (
    APP,
    CLIENT,
    DATABASE,
    FOOTPRINT,
    MEMBER,
    NO_CREATES,
    WITH_ANOTHER_DATABASE,
    answer,
)
from tests.members_and_directives.onboarding.take_over.conftest import (
    APP_ID,
    DATABASE_ID,
    KEPT,
    TAKES_OVER,
    kept_list,
    move_shown,
    text_of,
)

OTHER_FILES = (NO_CREATES, FOOTPRINT, WITH_ANOTHER_DATABASE)


def a_changed_list():
    kept = kept_list()
    kept["list"]["domains"] = ["https://new.example.test"]
    return text_of(kept)


def refuses_every_other_run(run, record, landlord):
    added = list(record.kept)
    for text in OTHER_FILES:
        outcome = run(text)
        assert (outcome.step, outcome.reason) == (Step.REFUSED, ANOTHER_THAN_APPROVED)
    assert (landlord.asked, record.kept) == ([], added)


def test_until_the_app_is_shown_as_moved_it_gives_what_the_move_reads(
    run, approved, record, landlord
):
    [proposed, _] = record.kept
    outcome = run(TAKES_OVER, kept=KEPT)
    assert outcome.step is Step.TO_MOVE
    assert json.loads(outcome.approval) == {
        "client": CLIENT,
        "list_fingerprint": proposed.take_over.list_fingerprint.sha256,
        "proposal_fingerprint": proposed.fingerprint.sha256,
        "app": {"name": APP, "uuid": APP_ID},
        "databases": [{"name": DATABASE, "uuid": DATABASE_ID}],
    }
    refuses_every_other_run(run, record, landlord)


def test_once_its_shown_as_moved_the_member_is_onboarded_and_nothing_is_created(
    run, taken, record, landlord
):
    assert type(record.kept[-1]) is Onboarded
    force = in_force(record.entries(MEMBER))
    assert force is not None
    assert force.onboarded.features == (ReadyFor.UPDATE, ReadyFor.DEPLOY, ReadyFor.BACKUPS)
    assert (landlord.asked, force.databases_not_ready) == ([], ())


def test_another_file_or_list_than_the_approved_one_isnt_proposed_once_the_app_has_moved(
    run, approved, record, landlord
):
    """The move is of the approval it was given, so another one could never be shown as moved."""
    moved, added = json.dumps(move_shown(record)), list(record.kept)
    outcome = run(TAKES_OVER, kept=a_changed_list(), moved=moved)
    assert (outcome.step, outcome.reason) == (Step.REFUSED, ANOTHER_THAN_APPROVED)
    assert (landlord.asked, record.kept) == ([], added)


def test_another_apps_takeover_doesnt_replace_it(run, approved, record):
    kept = kept_list()
    kept["app"] = kept["list"]["app"]["uuid"] = "app-uuid-2"
    text = TAKES_OVER.replace(APP_ID, "app-uuid-2")
    added = len(record.kept)
    outcome = run(text, kept=text_of(kept))
    assert (outcome.step, outcome.reason) == (Step.REFUSED, ANOTHER_THAN_APPROVED)
    assert len(record.kept) == added


@pytest.mark.parametrize("answered", [None, Answer.REFUSE, Answer.APPROVE])
def test_a_changed_list_of_the_same_app_replaces_it_and_nothing_is_ever_created(
    run, approved, record, landlord, answered
):
    moved = json.dumps(move_shown(record))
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
        Answer.APPROVE: Step.TO_MOVE,
    }.get(answered)
    assert landlord.asked == []
    # The list approved first, once more: it isn't the one to move any more.
    again = PROPOSED_BEFORE if answered is Answer.APPROVE else NOT_PROPOSED_LAST
    assert run(TAKES_OVER, kept=KEPT).reason == again
    assert run(TAKES_OVER, kept=KEPT, moved=moved).step is Step.REFUSED
    assert Onboarded not in [type(entry) for entry in record.kept]


def test_a_member_in_service_keeps_its_onboarding_until_the_app_has_moved(
    run, runs, record, landlord
):
    run(NO_CREATES)
    answer(record)
    run(NO_CREATES)
    before = in_force(record.entries(MEMBER))
    assert before is not None and ReadyFor.DEPLOY not in before.onboarded.features
    assert run(TAKES_OVER, kept=KEPT).step is Step.PROPOSED
    answer(record)
    landlord.asked.clear()
    assert run(TAKES_OVER, kept=KEPT).step is Step.TO_MOVE
    refuses_every_other_run(run, record, landlord)
    assert in_force(record.entries(MEMBER)) == before
    outcome = run(TAKES_OVER, kept=KEPT, moved=json.dumps(move_shown(record)))
    assert outcome.step is Step.ONBOARDED
    after = in_force(record.entries(MEMBER))
    assert after is not None and ReadyFor.DEPLOY in after.onboarded.features
    assert landlord.asked == []


def test_a_refused_takeover_doesnt_stop_another_onboarding_from_being_proposed(run, record):
    run(TAKES_OVER, kept=KEPT)
    answer(record, Answer.REFUSE)
    assert run(TAKES_OVER, kept=KEPT).step is Step.REFUSED_BY_THE_CLIENT
    assert run(WITH_ANOTHER_DATABASE).step is Step.PROPOSED
    assert record.kept[-1].take_over is None
