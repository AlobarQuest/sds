"""The migrations' runs, wired (D-172): work at Release whose statement names a member's databases,
stepped on the instance `wire` builds, reaches the landlord's migrate ask with the work's ask id
through the secret store station off the runner's loop. A refused run is stuck at Release; a run
the landlord's reply leaves couldn't check is asked again with the same ask id for rule 21's tries,
then raises from Release's step, couldn't check, and waits there. Neither deploys."""

import json
import threading
from dataclasses import dataclass

import pytest

from sds.identity_and_secrets import migrate_call
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_migrate import MIGRATE_PATH, migrate_body
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS, Refusal
from sds.instance.wiring import wire
from sds.orchestrator.conveyor import StageRaisedError
from sds.orchestrator.entries import Stuck
from sds.orchestrator.this_round import TRIES
from sds.release.calls import CouldntCheckError
from tests.identity_and_secrets.landlord.conftest import reply
from tests.instance.run.conftest import CREDENTIAL, changed
from tests.release.after_the_merge.deploys.conftest import THE_PART
from tests.release.after_the_merge.migrate.conftest import (
    FIRST,
    MAKE_PART,
    RUN_FIRST,
    headed,
    the_run,
)
from tests.release.conftest import START as AT_RELEASE
from tests.release.conftest import THE_MEMBER, WORK, WORK_NAME

REFUSED = reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value})
UNNAMED = reply(500, {"error": "made-up"})
# `off_the_loop.on_a_thread`'s name for the thread an ask runs on.
OFF_THE_LOOP = "a backup's ask"


@dataclass(frozen=True)
class Parts:
    """The member's footprint: an app that deploys, whose Make part names its migrations."""

    def release_part(self, member):
        return THE_MEMBER, THE_PART

    def make_part(self, member):
        return THE_MEMBER, MAKE_PART


def stepped(settings, outside, clock, landlord, answer):
    """Work at Release with the merge and the head read done, stepped on the wired instance, each
    ask off the loop let finish before the next step, while the landlord answers each run `answer`.
    Gives each migrate ask the landlord was sent."""
    clock.now = AT_RELEASE
    for entry in headed().entries():
        outside.record.add(entry)
    parts = Parts()
    wired = wire(
        settings,
        changed(outside, release_parts=parts, make_parts=parts),
        clock=clock,
        credential=CREDENTIAL,
    )
    landlord.answer(*[answer] * (TRIES + 1))
    for _ in range(4 * TRIES):
        wired.orchestrator.step(WORK, clock())
        for thread in threading.enumerate():
            if thread.name == OFF_THE_LOOP:
                thread.join(timeout=5)
    return migrate_asks(landlord)


def migrate_asks(landlord):
    return [sent for sent in landlord.sent if sent.url.endswith(MIGRATE_PATH)]


def test_a_run_reaches_the_landlords_migrate_ask_with_the_works_ask_id(
    settings, outside, clock, landlord
):
    [sent] = stepped(settings, outside, clock, landlord, REFUSED)
    run = the_run(FIRST)
    assert json.loads(sent.body) == migrate_body(run)
    assert run.ask_id == migrate_call.ask_id_of(WORK_NAME, run.commit, FIRST)


def test_a_refused_run_is_stuck_at_release_and_nothing_is_deployed(
    settings, outside, clock, landlord
):
    stepped(settings, outside, clock, landlord, REFUSED)
    stuck = [entry for entry in outside.record.entries(WORK) if type(entry) is Stuck]
    assert [entry.call_name for entry in stuck] == [RUN_FIRST]
    assert not any(sent.url.endswith(DEPLOY_PATH) for sent in landlord.sent)


def test_a_run_left_couldnt_check_is_tried_again_with_its_ask_id_then_waits_with_nothing_deployed(
    settings, outside, clock, landlord
):
    with pytest.raises(StageRaisedError) as raised:
        stepped(settings, outside, clock, landlord, UNNAMED)
    assert type(raised.value.__cause__) is CouldntCheckError
    asked = [json.loads(sent.body) for sent in migrate_asks(landlord)]
    assert asked == [migrate_body(the_run(FIRST))] * TRIES
    assert not [entry for entry in outside.record.entries(WORK) if type(entry) is Stuck]
    assert not any(sent.url.endswith(DEPLOY_PATH) for sent in landlord.sent)
