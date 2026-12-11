"""Rule 27 for an app that deploys: every call uses the candidate's commit, the one Verify
checked, never the later commit the write's reply names, and the done line names it once the app
reports running it."""

from sds.identity_and_secrets import deploy_call
from sds.modules.github import head_call
from sds.orchestrator.entries import Outcome
from sds.release.deploy import DEPLOY, HEAD, READ, RUNNING
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import (
    HEADS,
    THE_PART,
    deploy_reply,
    head_reply,
    reported,
    running_reply,
)
from tests.release.conftest import ANSWERS, COMMIT, TIP, AtRelease, put_reply


def already_there():
    """The write's reply names the default branch's later commit, `TIP`."""
    assert ANSWERS["already there"].commit == TIP
    return AtRelease().reply(put_reply(ANSWERS["already there"]))


def test_rule_27_the_head_read_and_the_deploy_ask_about_the_candidates_commit():
    at = already_there()
    head = run_with(at, THE_PART).call
    assert head is not None
    assert head_call.asked(head.ask) == COMMIT
    deploy = run_with(at.reply(head_reply(), name=HEAD), THE_PART).call
    assert deploy is not None
    assert deploy_call.asked(deploy.ask) == (THE_PART.app, COMMIT)


def test_rule_27_a_head_at_the_writes_later_commit_isnt_the_candidates():
    assert HEADS["another"].value == TIP
    at = already_there().reply(head_reply(HEADS["another"]), name=HEAD)
    returned = run_with(at, THE_PART)
    assert returned.outcome is Outcome.STUCK
    assert (returned.call, returned.stuck_on) == (None, HEAD)


def test_rule_27_the_app_reporting_the_writes_later_commit_isnt_done():
    at = already_there().reply(head_reply(), name=HEAD).reply(deploy_reply(), name=DEPLOY)
    returned = run_with(at.reply(running_reply(reported(TIP)), name=READ), THE_PART)
    assert returned.outcome is Outcome.CALL
    assert returned.call is not None
    assert returned.call.name == f"{READ}, read 2"


def test_rule_27_the_done_line_names_the_candidates_commit():
    at = already_there().reply(head_reply(), name=HEAD).reply(deploy_reply(), name=DEPLOY)
    returned = run_with(at.reply(running_reply(), name=READ), THE_PART)
    assert returned.line == f"the candidate's commit {COMMIT} {RUNNING}"
    assert TIP not in returned.line
