"""Release asks the write again when the GitHub module itself couldn't check it, up to `TRIES`
tries. Any other answer, and a reply that can't be read, is read as before, with no new call."""

import pytest

from sds.members_and_directives.footprint import ReleasePart
from sds.modules.github.write_answers import Why
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import WHY_RELEASE_FAILED, WhyReleaseFailed
from sds.orchestrator.this_round import TRIES, try_name
from sds.release.stage import (
    PUT,
    TRIES_USED,
    ActedOnError,
    CouldntCheckError,
    NoReleasePartError,
)
from tests.release.conftest import (
    ANSWERS,
    COMMIT,
    DOESNT_DEPLOY,
    EARLIER_COMMIT,
    MEMBER,
    MODULE_ACTOR,
    WORK,
    AtRelease,
    put_reply,
)

COULDNT = put_reply(ANSWERS["couldn't check"])
MOVED = WHY_RELEASE_FAILED.said(WhyReleaseFailed.THE_DEFAULT_BRANCH_MOVED)


def tried(*replies, part: ReleasePart | None = DOESNT_DEPLOY):
    """Work at Release whose write's tries had `replies`, in order, with `part` given."""
    at = AtRelease(part=part)
    for number, reply in enumerate(replies, start=1):
        at.reply(reply, name=try_name(PUT, number))
    return at


def test_the_modules_couldnt_check_leads_to_the_next_try():
    call = tried(COULDNT).run().call
    assert isinstance(call, ModuleCall)
    assert call.name == try_name(PUT, 2)
    assert call.may_act_on == (MEMBER,)


@pytest.mark.parametrize("name", ["done", "already there"])
def test_a_later_tries_landed_merge_is_read_as_today(name):
    raised = tried(COULDNT, put_reply(ANSWERS[name]), part=None).raised(NoReleasePartError)
    assert str(raised).startswith(f"{WORK}: ")


def test_after_its_last_try_the_write_raises_by_name_with_no_call():
    raised = tried(*[COULDNT] * TRIES).raised(CouldntCheckError)
    assert str(raised) == f"{WORK}: Release couldn't check the write's reply, because {TRIES_USED}"
    assert str(TRIES) in TRIES_USED


UNREADABLE = {
    "not JSON": Reply(by=MODULE_ACTOR, data="it landed"),
    "another candidate": put_reply(ANSWERS["couldn't check"], candidate=EARLIER_COMMIT),
    "another base": put_reply(ANSWERS["couldn't check"], verified=COMMIT),
}


@pytest.mark.parametrize("reply", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_a_reply_that_cant_be_read_is_never_asked_again(reply):
    tried(reply).raised(CouldntCheckError)


@pytest.mark.parametrize("reply", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_a_later_try_that_cant_be_read_raises_with_no_further_try(reply):
    tried(COULDNT, reply).raised(CouldntCheckError)


def test_a_couldnt_check_that_acted_on_something_is_never_asked_again():
    tried(put_reply(ANSWERS["couldn't check"], acted_on=(MEMBER,))).raised(ActedOnError)


def test_a_refusal_is_never_asked_again():
    returned = tried(put_reply(ANSWERS[f"refused: {Why.BRANCH_MOVED.name}"])).run()
    assert (returned.outcome, returned.facts, returned.call) == (Outcome.FAILED, (MOVED,), None)


def test_githubs_own_refusal_on_a_later_try_is_stuck_on_that_try_with_no_further_try():
    returned = tried(COULDNT, put_reply(ANSWERS[f"refused: {Why.GITHUB.name}"])).run()
    assert (returned.outcome, returned.stuck_on, returned.call) == (
        Outcome.STUCK,
        try_name(PUT, 2),
        None,
    )
