"""Rule 23: a secret never appears in the record. No reply text beyond the branch, commit, and head
ids reaches Watch and report's line or its errors."""

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.orchestrator.calls import Reply
from sds.watch_and_report.calls import CouldntCheckError
from sds.watch_and_report.read_again import READ
from tests.watch_and_report.conftest import (
    COMMIT,
    DEPLOYS,
    HOST,
    MARKER,
    MODULE_ACTOR,
    PATH,
    AtWatch,
    branch,
    delete_reply,
    station,
)

DELETE = asked_to_delete(branch(1), COMMIT)


def test_rule_23_an_unread_delete_reply_isnt_repeated_in_the_error():
    at = AtWatch().reply(DELETE, Reply(by=MODULE_ACTOR, data=f'{{"answer":"{MARKER}"}}'))

    assert MARKER not in str(at.raised(CouldntCheckError))


def test_rule_23_an_unread_read_reply_isnt_repeated_in_the_error():
    at = AtWatch(deployed=True, part=DEPLOYS)
    at.reply(DELETE, delete_reply(branch(1), COMMIT, BranchDelete.DELETED))
    at.reply(READ, Reply(by=MODULE_ACTOR, data=f'{{"answer":"{MARKER}"}}'))

    assert MARKER not in str(at.raised(CouldntCheckError))


def test_rule_23_the_line_holds_no_address_of_the_app():
    _, returned = AtWatch(deployed=True, part=DEPLOYS).answer(station(reads=[COMMIT]))

    assert HOST not in returned.line
    assert PATH not in returned.line
