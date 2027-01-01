"""`sds-rotate-secret`: an ask starts the rotation and says how it stands, and a show says how one
stands until it ends. Rotated is only a switch that was done, in work that finished."""

import json
from datetime import timedelta

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import ROTATED
from sds.identity_and_secrets.rotation_record import Stands, how_it_stands
from sds.instance.rotate_secret import COULDNT_CHECK, NO_ROTATION, SHOWN
from sds.instance.rotation_shown import shown_from, text_of
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Replied, WhyRotate
from sds.orchestrator.stages import Stage
from tests.identity_and_secrets.rotation.conftest import OLD, SECRET
from tests.instance.report_exposure.conftest import CLIENT
from tests.instance.rotate_secret.conftest import NOW
from tests.members_and_directives.rotation.conftest import WARDEN


@pytest.fixture
def asked(flow, ask):
    """A rotation the Warden asked for, which the flow's steps go on with."""
    done = ask()
    assert done.code == SHOWN
    flow.work = done.shown.work
    return flow


def test_an_ask_starts_the_rotation_and_a_show_follows_it_until_its_rotated(asked, show):
    assert show(asked.work).shown.stands is Stands.NOT_ENDED
    asked.run_to(Stage.VERIFY)
    waits = show(asked.work).shown
    assert (waits.stands, waits.why) == (Stands.NOT_ENDED, "it's at Verify")

    assert asked.run().kind is StepKind.FINISHED

    done = show(asked.work)
    assert (done.code, done.shown.stands, done.shown.why) == (SHOWN, Stands.ROTATED, "")
    assert (done.shown.client, done.shown.secret) == (CLIENT.name, SECRET)
    assert done.shown.rotates == ROTATED


@pytest.mark.parametrize("secret", ROTATED)
def test_each_secret_sds_rotates_can_be_asked_for(ask, secret):
    assert ask(secret).shown.secret == secret


def test_a_stuck_rotation_is_failed_until_a_retry(asked, show, retried):
    asked.world.change_manager.healthy = Answer.FAILED
    asked.world.change_manager.refuse.add(OLD.reveal())
    assert asked.run().kind is StepKind.STUCK

    stuck = show(asked.work).shown
    assert (stuck.stands, stuck.why) == (Stands.FAILED, "it's stuck at Release")

    retried(asked)
    assert show(asked.work).shown.stands is Stands.NOT_ENDED


def test_a_rotation_that_used_up_its_rounds_is_failed(asked, show):
    asked.world.change_manager.healthy = Answer.FAILED
    assert asked.run().kind is StepKind.STOPPED

    failed = show(asked.work).shown
    assert (failed.stands, failed.why) == (Stands.FAILED, "it's stopped at Release")


@pytest.mark.parametrize("stage", [Stage.PROPOSE, Stage.RELEASE, Stage.WATCH_AND_REPORT])
def test_a_closed_rotation_is_failed_wherever_it_was_closed(asked, show, stage):
    asked.run_to(stage)
    place = asked.stands
    asked.record.add(Closed(work=asked.work, stage=stage, round=place.round, by=WARDEN, at=NOW))
    closed = show(asked.work).shown
    assert (closed.stands, closed.why) == (Stands.FAILED, f"the Warden closed it at {stage.value}")
    asked.run()
    assert show(asked.work).shown.stands is Stands.FAILED


def test_a_rotation_that_finished_with_no_reply_to_its_switch_is_failed(asked):
    asked.run()
    entries = [
        each
        for each in asked.record.entries(asked.work)
        if not (isinstance(each, Replied) and each.stage is Stage.RELEASE)
    ]

    stands, why = how_it_stands(asked.work, entries)

    assert stands is Stands.FAILED and "without a switch" in why


def test_an_ask_beside_a_rotation_that_may_have_switched_says_which_it_waits_for(flow, ask):
    flow.report(WhyRotate.PAST_ITS_AGE)
    flow.run_to(Stage.WATCH_AND_REPORT)
    asked = NOW + timedelta(minutes=1)

    waits = ask(ask=asked.isoformat(), at=asked).shown

    assert waits.stands is Stands.NOT_ENDED and waits.work != flow.work
    assert flow.work in waits.why


def test_a_work_that_isnt_a_rotation_in_the_record_is_couldnt_check(show):
    done = show("a made-up work")
    assert (done.code, done.shown, done.line["reason"]) == (COULDNT_CHECK, None, NO_ROTATION)


def test_a_record_that_cant_be_read_is_couldnt_check(asked, ask, show, parts):
    def broken(*given):
        raise OSError("made-up failure")

    work = asked.work
    parts.record.entries = broken

    for done in (ask(), show(work)):
        assert done.code == COULDNT_CHECK and "made-up failure" not in done.said


def test_settings_that_cant_be_read_are_couldnt_check(ask, tmp_path):
    path = tmp_path / "empty.toml"
    path.write_text("")
    assert ask(settings=path).code == COULDNT_CHECK


def test_what_the_command_prints_is_read_back_whole(asked, show):
    shown = show(asked.work).shown
    assert shown_from(text_of(shown)) == shown


@pytest.mark.parametrize(
    "changed",
    [
        {"stands": "done"},
        {"stands": ["rotated"]},
        {"why": 1},
        {"why": ""},
        {"work": ""},
        {"client": " "},
        {"secret": "another"},
        {"rotates": []},
        {"rotates": SECRET},
        {"rotates": [SECRET, 1]},
        {"more": "a key"},
    ],
)
def test_a_line_outside_the_contract_shows_nothing(asked, show, changed):
    line = show(asked.work).line
    assert shown_from(json.dumps(line)) is not None
    assert shown_from(json.dumps(line | changed)) is None
