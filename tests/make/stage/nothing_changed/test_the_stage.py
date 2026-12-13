"""Make's stage after a round's write that found nothing to write: the install changed nothing.

Make reads the dependency's locked version at the head, the base, on both sides of the GitHub
module's lock read, acting on nothing (D-165). Exactly the approved version: the launch is removed
as after a `Made`, and Make gives back "nothing was needed" with its fact, why Make ends the work,
and says the launch was left, and why, when its removal was refused or couldn't check in every try.
Not there, or any other version, even one that differs only by a `v` or a build part: the work is
stuck at Make on the lock read's reply. Couldn't check is asked again, then raises as every call
does."""

import pytest

from sds.identity_and_secrets import launch_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.errors import CouldntCheckError
from sds.make.stuck import LOCK_STUCK_LINE, STUCK, stuck_line
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.entries import Outcome, WhyLeft
from sds.orchestrator.kind_of_work import WHY_MAKE_ENDS_THE_WORK, WhyMakeEndsTheWork
from sds.orchestrator.stage_contract import Returned, contract_problems
from tests.make.stage.conftest import (
    HEAD,
    LAUNCH,
    LOCK,
    LOCK_ANSWERS,
    MEMBER,
    REMOVE,
    REMOVE_ANSWERS,
    AtMake,
    lock_ask,
    lock_reply,
    remove_reply,
    try_of,
)

FACT = (WHY_MAKE_ENDS_THE_WORK.said(WhyMakeEndsTheWork.ALREADY_AT_THE_APPROVED_VERSION),)
SAID = (
    f"the install changed nothing, since the dependency was already at the approved version at "
    f"the base {HEAD}, and the launch was "
)
NOT_THE_APPROVED = ["not there", "another version", "a v prefix", "a build part"]


def test_a_write_with_nothing_to_write_reads_the_locked_version_at_the_head(at_make):
    call = at_make.nothing_to_write().call()
    assert (call.name, call.module, call.ask) == (LOCK, GITHUB, lock_ask(HEAD))


def test_the_lock_read_acts_on_nothing():
    call = AtMake().nothing_to_write().call()
    assert (call.may_act_on, call.may_delete) == ((), ())


def test_the_approved_version_at_the_head_removes_the_launch():
    call = AtMake().already_there().call()
    asked = launch_call.remove_ask(LAUNCH)
    assert (call.name, call.module, call.ask) == (REMOVE, SECRET_STORE, asked)
    assert (call.may_act_on, call.may_delete) == ((MEMBER, LAUNCH), (LAUNCH,))


@pytest.mark.parametrize("answer", ["removed", "already gone"])
def test_once_the_launch_is_removed_make_needed_nothing_and_says_why(answer):
    at = AtMake().already_there().reply(REMOVE, remove_reply(REMOVE_ANSWERS[answer]))
    returned = at.run()
    assert returned == Returned(Outcome.NOTHING_NEEDED, SAID + answer, facts=FACT)
    assert contract_problems(at.given(), returned) == ()


def test_a_refused_removal_leaves_the_launch_and_says_so():
    at = AtMake().already_there().reply(REMOVE, remove_reply(REMOVE_ANSWERS["refused"]))
    returned = at.run()
    left = SAID + "left for the landlord's time limit"
    assert returned == Returned(Outcome.NOTHING_NEEDED, left, facts=FACT, left=WhyLeft.REFUSED)
    assert contract_problems(at.given(), returned) == ()


def test_a_removal_that_couldnt_check_each_try_leaves_the_launch_and_says_so():
    at = AtMake().already_there()
    for number in (1, 2, 3):
        assert at.call().name == try_of(REMOVE, number)
        at.reply(try_of(REMOVE, number), remove_reply(REMOVE_ANSWERS["couldn't check"]))
    returned = at.run()
    assert (returned.outcome, returned.left, returned.facts) == (
        Outcome.NOTHING_NEEDED,
        WhyLeft.COULDNT_CHECK,
        FACT,
    )
    assert contract_problems(at.given(), returned) == ()


@pytest.mark.parametrize("answer", NOT_THE_APPROVED)
def test_anything_but_exactly_the_approved_version_is_stuck_on_the_lock_reads_reply(answer):
    at = AtMake().nothing_to_write().lock(lock_reply(LOCK_ANSWERS[answer]))
    returned = at.run()
    assert returned == Returned(Outcome.STUCK, LOCK_STUCK_LINE, stuck_on=LOCK)
    assert contract_problems(at.given(), returned) == ()


def test_the_stuck_line_says_only_what_sds_knows():
    assert LOCK_STUCK_LINE == (
        "the install changed nothing, and the starting commit's lock file doesn't hold the "
        f"approved version, {STUCK}"
    )


@pytest.mark.parametrize("answer", NOT_THE_APPROVED)
def test_the_stuck_line_is_read_again_from_the_record(answer):
    at = AtMake().nothing_to_write().lock(lock_reply(LOCK_ANSWERS[answer]))
    assert stuck_line(at.given(), LOCK) == LOCK_STUCK_LINE


def test_a_lock_read_that_couldnt_check_is_asked_again():
    at = AtMake().nothing_to_write().lock(lock_reply(LOCK_ANSWERS["couldn't check"]))
    assert at.call().name == try_of(LOCK, 2)
    at.lock(lock_reply(), name=try_of(LOCK, 2))
    assert at.call().name == REMOVE


def test_a_lock_reply_that_cant_be_read_is_asked_again():
    at = AtMake().nothing_to_write().lock(lock_reply(base="c" * 40))
    assert at.call().name == try_of(LOCK, 2)


def test_a_lock_read_that_couldnt_check_each_try_raises():
    at = AtMake().nothing_to_write()
    for number in (1, 2, 3):
        at.lock(lock_reply(LOCK_ANSWERS["couldn't check"]), name=try_of(LOCK, number))
    at.raised(CouldntCheckError)
