"""D-154: once the running-commit read confirms the merged commit, Watch and report asks the health
module whether the app answers its health check. Passed adds its part to the done line; failed
raises by name, holding whether the app was failing before the merge, unless it wasn't failing then,
when it asks the rollback (`test_the_revert`); couldn't check is asked again, then raised; work with
no running-commit read has no health read."""

import pytest

from sds.modules.health import call as health
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.calls import ActedOnError, CouldntCheckError, NotByTheModuleError
from sds.watch_and_report.health_after import HEALTH, HEALTHY, TRIES_USED, WHAT, HealthFailedError
from sds.watch_and_report.stage import ENDED_LINE, NOTHING_LINE
from tests.watch_and_report.conftest import (
    COMMIT,
    COULDNT,
    DEPLOYS,
    DOESNT_DEPLOY,
    FAILED,
    HOST,
    MODULE_ACTOR,
    OTHER,
    PASSED,
    WORK,
    AtWatch,
    branch,
    called,
    health_due,
    health_reply,
    station,
)

WARDEN = Actor(ActorKind.WARDEN, "the Warden")


def test_once_the_merged_commit_is_confirmed_the_next_step_gives_the_health_call():
    call = called(health_due().run())

    assert call.name == HEALTH
    assert call.module == health.MODULE
    assert call.ask == health.ask(HOST, DEPLOYS.health_path)
    assert (call.may_act_on, call.may_delete) == ((), ())


@pytest.mark.parametrize("reads", [[], [OTHER], [None]], ids=["no reply", "another", "couldn't"])
def test_before_the_running_commit_read_passes_the_health_read_is_never_asked(reads):
    calls, _ = AtWatch(deployed=True, part=DEPLOYS).answer(
        station(reads=reads), steps=1 + len(reads)
    )

    assert all(call.module != health.MODULE for call in calls)


def test_passed_gives_the_done_line_with_the_health_part():
    returned = health_due().reply(HEALTH, health_reply(PASSED)).run()

    assert returned.outcome is Outcome.DONE
    assert returned.line == (
        f"the round branch {branch(1)} was deleted; "
        f"the app still reports the merged commit {COMMIT}; {HEALTHY}"
    )


@pytest.mark.parametrize(
    ("before", "failing_before"),
    [(FAILED, True), (COULDNT, None)],
    ids=["failing before", "couldn't check before"],
)
def test_failed_raises_holding_whether_it_was_failing_before_the_merge(before, failing_before):
    raised = health_due(before).reply(HEALTH, health_reply(FAILED)).raised(HealthFailedError)

    assert (raised.work, raised.round) == (WORK, 1)
    assert raised.failing_before is failing_before


def test_couldnt_check_is_asked_again_with_the_next_tries_name():
    returned = health_due().reply(HEALTH, health_reply(COULDNT)).run()

    assert called(returned).name == try_name(HEALTH, 2)


def test_after_the_last_try_couldnt_check_raises_with_this_reads_names():
    at = health_due()
    for number in range(1, TRIES + 1):
        at.reply(try_name(HEALTH, number), health_reply(COULDNT))

    raised = at.raised(CouldntCheckError)

    assert str(raised) == (
        f"{WORK}: Watch and report couldn't check {WHAT}'s reply, because {TRIES_USED}"
    )


def test_a_persons_reply_raises():
    reply = health_reply(PASSED, by=WARDEN)
    health_due().reply(HEALTH, reply, stood_in_for=health.MODULE).raised(NotByTheModuleError)


def test_an_unreadable_reply_raises():
    health_due().reply(HEALTH, Reply(by=MODULE_ACTOR, data="passed")).raised(CouldntCheckError)


def test_an_acted_on_reply_raises():
    reply = health_reply(PASSED, acted_on=(branch(1),))
    health_due().reply(HEALTH, reply).raised(ActedOnError)


@pytest.mark.parametrize(
    "at",
    [
        AtWatch(deployed=True, part=DOESNT_DEPLOY, released=None),
        AtWatch(part=DOESNT_DEPLOY),
        AtWatch(deployed=True, ended=True),
        AtWatch(released=Outcome.FAILED, deployed=True, part=DEPLOYS),
    ],
    ids=["doesn't deploy", "not deployed", "ended", "release failed"],
)
def test_work_with_no_running_commit_read_has_no_health_read_and_todays_line(at):
    calls, returned = at.answer(station())

    assert all(call.module != health.MODULE for call in calls)
    assert returned.outcome is Outcome.DONE
    assert returned.line == f"the round branch {branch(1)} was deleted"


@pytest.mark.parametrize(
    ("at", "line"),
    [
        (AtWatch(made=[None], released=None, part=DOESNT_DEPLOY), NOTHING_LINE),
        (AtWatch(made=[None], deployed=True, ended=True), ENDED_LINE),
    ],
    ids=["nothing", "ended"],
)
def test_work_with_no_read_keeps_its_nothing_was_needed_line(at, line):
    assert (at.run().outcome, at.run().line) == (Outcome.NOTHING_NEEDED, line)
