"""Rule 30: everything that arrives from outside SDS is checked before it's used. A reply that
doesn't match what was asked, can't be read, or isn't by the module itself is refused, as Release's
are."""

import pytest

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.watch_and_report.calls import CouldntCheckError, NotByTheModuleError
from sds.watch_and_report.read_again import READ
from tests.watch_and_report.conftest import (
    COMMIT,
    DEPLOYS,
    MODULE_ACTOR,
    OTHER,
    AtWatch,
    branch,
    delete_reply,
    read_reply,
)

DELETE = asked_to_delete(branch(1), COMMIT)
WARDEN = Actor(ActorKind.WARDEN, "the Warden")


@pytest.mark.parametrize(
    "reply",
    [
        delete_reply(branch(2), COMMIT, BranchDelete.ALREADY_GONE),
        delete_reply(branch(1), OTHER, BranchDelete.ALREADY_GONE),
        Reply(by=MODULE_ACTOR, data="not a reply"),
    ],
    ids=["another branch", "another commit", "not a reply"],
)
def test_rule_30_a_delete_reply_that_doesnt_match_the_ask_is_refused(reply):
    at = AtWatch().reply(DELETE, reply)

    at.raised(CouldntCheckError)


@pytest.mark.parametrize(
    "reply",
    [
        read_reply(COMMIT, host="app-b.example.com"),
        read_reply(COMMIT, path="/other"),
        Reply(by=MODULE_ACTOR, data="not a reply"),
    ],
    ids=["another host", "another path", "not a reply"],
)
def test_rule_30_a_read_reply_that_doesnt_match_the_ask_is_refused(reply):
    at = AtWatch(deployed=True, part=DEPLOYS)
    at.reply(DELETE, delete_reply(branch(1), COMMIT, BranchDelete.DELETED)).reply(READ, reply)

    at.raised(CouldntCheckError)


def test_rule_30_a_reply_a_person_gave_in_the_modules_place_is_refused():
    reply = delete_reply(branch(1), COMMIT, BranchDelete.DELETED, by=WARDEN)
    at = AtWatch().reply(DELETE, reply, stood_in_for="GitHub")

    at.raised(NotByTheModuleError)
