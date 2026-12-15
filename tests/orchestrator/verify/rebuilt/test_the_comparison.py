"""Verify in a rebuilt round of work someone asked for, whose checks pass: it asks the GitHub module
whether the rebuilt change is the same as the accepted round's, and its done line says the answer as
a fact (D-136). A reply it can't trust is couldn't be compared, and only the module's own couldn't
check is asked again."""

import pytest

from sds.modules.github import same_change_call
from sds.modules.github.files_changed_call import MODULE
from sds.modules.github.same_change import Compared
from sds.modules.github.same_change_call import Rounds
from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import REBUILT_CHANGE, RebuiltChange
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import contract_problems, given_to_a_stage
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, try_name
from sds.verify.stage import COMMIT_CHECKED, SAME_CHANGE
from tests.orchestrator.verify.conftest import BASE, COMMIT, ROUND_2_BASE, ROUND_2_COMMIT
from tests.orchestrator.verify.rebuilt.conftest import (
    SECOND,
    THIRD,
    THIRD_BASE,
    THIRD_COMMIT,
    compared_reply,
)

ROUND_2 = Rounds(BASE, COMMIT, ROUND_2_BASE, ROUND_2_COMMIT)
COULDNT = compared_reply(ROUND_2, Compared.COULDNT_CHECK)
COULDNT_BE_COMPARED = (REBUILT_CHANGE.said(RebuiltChange.COULDNT_BE_COMPARED),)


def to_round_2(rebuilding):
    """Round 1 accepted by the client, Release failed because the branch moved, and round 2 at
    Verify with its files read replied to, and Verify's stage run on it."""
    rebuilding.verified()
    rebuilding.rebuild(SECOND)
    rebuilding.to_the_comparison()
    return rebuilding.flow


def its_line(rebuilding, round=2):
    line = rebuilding.line_in(round)
    assert line is not None
    return line


def its_checks(line):
    """What a done line says of its checks, without the commit it names."""
    checks, commit = line.line.rsplit("; ", 1)
    assert commit.startswith(f"{COMMIT_CHECKED}: ")
    return checks


def test_the_same_change_call_comes_first_naming_both_rounds(rebuilding):
    to_round_2(rebuilding)
    [called] = rebuilding.same_change_calls()
    assert (called.round, called.name, called.call.module) == (2, SAME_CHANGE, MODULE)
    assert called.call.ask == same_change_call.ask(ROUND_2)
    assert (called.call.may_act_on, called.call.may_delete) == ((), ())
    assert rebuilding.line_in(2) is None


@pytest.mark.parametrize(
    ("compared", "said"),
    [
        (Compared.THE_SAME, "the same as the accepted round's"),
        (Compared.DIFFERENT, "different from the accepted round's"),
        (Compared.COULDNT_CHECK, "couldn't be compared"),
    ],
    ids=["the same", "different", "couldn't check"],
)
def test_the_done_line_says_the_modules_answer(rebuilding, compared, said):
    rebuilding.compared = compared
    if compared is Compared.COULDNT_CHECK:
        rebuilding.same_by_try = {number: COULDNT for number in range(1, TRIES + 1)}
    to_round_2(rebuilding)
    rebuilding.through_the_comparison()
    line = its_line(rebuilding)
    assert line.outcome is Outcome.DONE
    assert line.facts == (("rebuilt change", said),)


def test_the_line_names_its_own_commit_and_no_reply(rebuilding):
    to_round_2(rebuilding)
    rebuilding.through_the_comparison()
    line = its_line(rebuilding)
    assert line.line.endswith(f"; {COMMIT_CHECKED}: {ROUND_2_COMMIT}")
    held = f"{its_checks(line)} {line.facts}"
    for commit in (BASE, COMMIT, ROUND_2_BASE, ROUND_2_COMMIT):
        assert commit not in held
    assert its_checks(line) == its_checks(its_line(rebuilding, round=1))


def test_the_modules_own_couldnt_check_is_asked_again_up_to_the_tries(rebuilding):
    rebuilding.same_by_try = {number: COULDNT for number in range(1, TRIES + 1)}
    to_round_2(rebuilding)
    rebuilding.through_the_comparison()
    names = [called.name for called in rebuilding.same_change_calls()]
    assert names == [try_name(SAME_CHANGE, number) for number in range(1, TRIES + 1)]
    assert rebuilding.asked_rounds() == [ROUND_2] * TRIES
    assert its_line(rebuilding).facts == COULDNT_BE_COMPARED


def test_a_later_try_that_answers_gives_its_answer(rebuilding):
    rebuilding.same_by_try = {1: COULDNT}
    to_round_2(rebuilding)
    rebuilding.through_the_comparison()
    assert len(rebuilding.same_change_calls()) == 2
    assert its_line(rebuilding).facts == (REBUILT_CHANGE.said(RebuiltChange.THE_SAME),)


OTHER_ROUNDS = Rounds(BASE, COMMIT, ROUND_2_BASE, "7" * 40)


@pytest.mark.parametrize(
    "data",
    [compared_reply(OTHER_ROUNDS, Compared.THE_SAME), "not a comparison", '{"answer": "the same"}'],
    ids=["for other rounds", "not JSON", "missing the rounds"],
)
def test_a_reply_it_cant_read_is_couldnt_be_compared_at_once(rebuilding, data):
    rebuilding.same = data
    to_round_2(rebuilding)
    rebuilding.through_the_comparison()
    assert len(rebuilding.same_change_calls()) == 1
    line = its_line(rebuilding)
    assert line.outcome is Outcome.DONE
    assert line.facts == COULDNT_BE_COMPARED


def test_a_persons_reply_is_couldnt_be_compared_whatever_it_says(rebuilding):
    flow = rebuilding.flow
    rebuilding.verified()
    rebuilding.rebuild(SECOND)
    assert rebuilding.past_the_files_read()
    del flow.modules[MODULE]
    flow.person.script = lambda _placed: Reply(
        by=flow.client, data=compared_reply(ROUND_2, Compared.THE_SAME)
    )
    assert flow.step().kind is StepKind.RAN
    [called] = rebuilding.same_change_calls()
    assert called.stands_in_for == MODULE
    assert flow.step().kind is StepKind.REPLIED
    assert rebuilding.replies()[-1].stood_in_for == MODULE
    assert flow.step().kind is StepKind.RAN
    assert len(rebuilding.same_change_calls()) == 1
    assert its_line(rebuilding).facts == COULDNT_BE_COMPARED


def test_a_chain_names_the_round_the_client_accepted(rebuilding):
    to_round_2(rebuilding)
    rebuilding.through_the_comparison()
    rebuilding.rebuild(THIRD, accepted="SDS")
    rebuilding.to_the_comparison()
    accepted = Rounds(BASE, COMMIT, THIRD_BASE, THIRD_COMMIT)
    assert rebuilding.asked_rounds()[-1] == accepted
    rebuilding.through_the_comparison()
    assert its_line(rebuilding, round=3).facts == (REBUILT_CHANGE.said(RebuiltChange.THE_SAME),)


def test_the_same_given_gives_the_same_call(rebuilding):
    flow = rebuilding.flow
    rebuilding.verified()
    rebuilding.rebuild(SECOND)
    assert rebuilding.past_the_files_read()
    entries = flow.record.entries(flow.work)
    place = where_it_stands(flow.work, entries)
    assert place is not None
    given = given_to_a_stage(place, entries)
    stage = flow.stages[Stage.VERIFY]
    returned = stage.run(given)
    assert returned == stage.run(given)
    assert returned.call is not None
    assert returned.call.name == SAME_CHANGE
    assert contract_problems(given, returned) == ()


def test_couldnt_be_compared_never_turns_the_line_into_anything_but_done(rebuilding):
    rebuilding.same_by_try = {number: COULDNT for number in range(1, TRIES + 1)}
    to_round_2(rebuilding)
    rebuilding.through_the_comparison()
    line = its_line(rebuilding)
    assert (line.outcome, line.facts) == (Outcome.DONE, COULDNT_BE_COMPARED)
    assert its_checks(line) == its_checks(its_line(rebuilding, round=1))
