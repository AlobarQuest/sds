"""The write's reply, each answer: no answer here gives Release a done line. A moved default
branch gives a failed line saying so, and GitHub's own refusal gives the work out as stuck. What
Release does after the other answers isn't built, so each raises an error by name, and none repeats
the reply. Couldn't check raises after its last try."""

import pytest

from sds.modules.github.write_answers import Why
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import WHY_RELEASE_FAILED, WhyReleaseFailed
from sds.orchestrator.this_round import TRIES, try_name
from sds.release.stage import (
    AFTER_THE_MERGE,
    MOVED_LINE,
    PUT,
    TRIES_USED,
    BrokenGuaranteeError,
    CouldntCheckError,
    NotBuiltError,
)
from tests.release.conftest import ANSWERS, WORK, AtRelease, put_reply


def answered(name):
    return AtRelease().reply(put_reply(ANSWERS[name]))


def not_built(name, case):
    raised = answered(name).raised(NotBuiltError)
    assert str(raised) == f"{WORK}: Release stops at the write's reply: {case}"


@pytest.mark.parametrize("name", ["done", "already there"])
def test_until_the_deploy_piece_a_merge_that_landed_is_refused_as_not_built(name):
    """What Release gives out after the merge is the deploy piece's (D-126), which changes this
    test."""
    not_built(name, AFTER_THE_MERGE)


def test_a_moved_default_branch_gives_a_failed_line_with_the_fact_alone():
    returned = answered(f"refused: {Why.BRANCH_MOVED.name}").run()
    assert (returned.outcome, returned.line) == (Outcome.FAILED, MOVED_LINE)
    assert returned.facts == (WHY_RELEASE_FAILED.said(WhyReleaseFailed.THE_DEFAULT_BRANCH_MOVED),)
    assert (returned.call, returned.names, returned.stuck_on) == (None, (), None)


def test_githubs_own_refusal_gives_stuck_naming_the_replys_call():
    returned = answered(f"refused: {Why.GITHUB.name}").run()
    assert (returned.outcome, returned.stuck_on) == (Outcome.STUCK, PUT)


def test_a_write_that_couldnt_check_raises_by_name_after_its_last_try():
    at = AtRelease()
    for number in range(1, TRIES + 1):
        at.reply(put_reply(ANSWERS["couldn't check"]), name=try_name(PUT, number))
    raised = at.raised(CouldntCheckError)
    assert str(raised) == f"{WORK}: Release couldn't check the write's reply, because {TRIES_USED}"


def test_a_candidate_not_built_on_its_base_is_a_broken_guarantee():
    raised = answered(f"refused: {Why.CANDIDATE.name}").raised(BrokenGuaranteeError)
    assert "Verify" in str(raised)
    assert str(raised).startswith(f"{WORK}: ")


def test_release_on_the_conveyor_calls_once_and_raises_on_the_reply(releasing):
    releasing.to_the_reply()
    [called] = releasing.calls()
    [replied] = releasing.replies()
    assert (called.round, replied.round) == (1, 1)
    releasing.raised(NotBuiltError)
