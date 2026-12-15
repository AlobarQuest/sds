"""Verify's stage on the conveyor: the files read as a module call, the three checks, and how their
answers make one outcome."""

import pytest

from sds.make.candidate import Candidate
from sds.modules.github import member_checks_call
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.files_changed_call import ASKED, MODULE, ask, reply
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import given_to_a_stage
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.verify import kind_check, statement, touched_files
from sds.verify.stage import FILES_READ, MakesLineError
from tests.orchestrator.verify.conftest import (
    APPROVED_FILE,
    APPROVED_SETTING,
    BASE,
    COMMIT,
    COULDNT,
    FAILS,
    OFF_FILE,
    OFF_SETTING,
    UNCHECKED,
    candidate,
    files_answer,
)


def test_with_a_commit_the_stage_calls_the_github_module_first(verifying):
    verifying.to_verify()
    verifying.flow.step()
    [called] = verifying.files_calls()
    call = called.call
    assert type(call) is ModuleCall
    assert (call.name, call.module) == (FILES_READ, MODULE)
    assert (call.may_act_on, call.may_delete, call.passes) == ((), (), ())
    assert called.stands_in_for is None
    assert verifying.kinds_check.seen == []
    assert verifying.verify_lines() == []


def test_the_station_is_asked_for_the_candidates_base_and_commit(verifying):
    verifying.to_the_check()
    placed = [placed.call.ask for placed in verifying.flow.module.placed]
    assert placed == [ask(BASE, COMMIT), member_checks_call.ask(COMMIT)]


def test_files_on_the_list_and_every_check_passed_is_done(verifying):
    verifying.to_the_check(candidate(statement=((ItemKind.SETTING, APPROVED_SETTING),)))
    assert verifying.outcome() is Outcome.DONE
    [line] = verifying.verify_lines()
    for check in (touched_files.CHECK, statement.CHECK, kind_check.CHECK):
        assert f"{check}: passed" in line.line


def test_a_file_off_the_list_fails(verifying):
    verifying.paths = frozenset({APPROVED_FILE, OFF_FILE})
    verifying.to_the_check()
    assert verifying.outcome() is Outcome.FAILED


def test_a_statement_item_off_the_list_fails(verifying):
    verifying.to_the_check(candidate(statement=((ItemKind.SETTING, OFF_SETTING),)))
    assert verifying.outcome() is Outcome.FAILED


def test_a_kinds_check_that_fails_fails(verifying):
    verifying.kinds_check.found = FAILS
    verifying.to_the_check()
    assert verifying.outcome() is Outcome.FAILED
    assert verifying.kinds_check.seen == [candidate()]


@pytest.mark.parametrize(
    "couldnt",
    ["the files read", "the kind's check", "a file the list won't compare"],
)
def test_failed_outranks_couldnt_check(verifying, couldnt):
    failing_statement = candidate(statement=((ItemKind.SETTING, OFF_SETTING),))
    if couldnt == "the files read":
        verifying.read = reply(BASE, COMMIT, GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="x"))
    elif couldnt == "the kind's check":
        verifying.kinds_check.found = COULDNT
    else:
        verifying.paths = frozenset({"../outside.py"})
    verifying.to_the_check(failing_statement)
    assert verifying.outcome() is Outcome.FAILED


COULDNT_READS = {
    "not there": '{"answer":"not there","base":"' + BASE + '","commit":"' + COMMIT + '"}',
    "not JSON": "the files are fine",
    "an unknown key": files_answer([APPROVED_FILE])[:-1] + ',"more":1}',
    "another base": files_answer([APPROVED_FILE], base="5" * 40),
    "another commit": files_answer([APPROVED_FILE], commit="5" * 40),
    "a duplicate path": files_answer([APPROVED_FILE]).replace(
        f'["{APPROVED_FILE}"]', f'["{APPROVED_FILE}","{APPROVED_FILE}"]'
    ),
    "no paths": files_answer([]),
}


@pytest.mark.parametrize("read", COULDNT_READS.values(), ids=COULDNT_READS.keys())
def test_a_files_read_that_couldnt_check_raises_by_name_and_adds_no_line(verifying, read):
    verifying.read = read
    verifying.to_the_check()
    raised = verifying.raised()
    assert touched_files.CHECK in str(raised)


def test_a_files_read_the_module_couldnt_check_raises_by_name_after_its_last_try(verifying):
    verifying.read = reply(BASE, COMMIT, GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="x"))
    verifying.to_the_check()
    verifying.through_the_tries()
    assert touched_files.CHECK in str(verifying.raised())
    assert verifying.verify_lines() == []


def test_a_file_the_list_wont_compare_raises_by_name(verifying):
    verifying.paths = frozenset({"../outside.py"})
    verifying.to_the_check()
    assert touched_files.CHECK in str(verifying.raised())


def test_a_kinds_check_that_couldnt_check_raises_by_name(verifying):
    verifying.kinds_check.found = COULDNT
    verifying.to_the_check()
    assert kind_check.CHECK in str(verifying.raised())


def test_a_kind_with_no_declared_check_raises_by_name(verifying):
    verifying.to_the_check(kind=UNCHECKED.name)
    assert kind_check.CHECK in str(verifying.raised())


def test_with_no_commit_no_call_is_made_and_the_statement_and_kind_decide(verifying):
    verifying.to_verify(Candidate(statement=((ItemKind.SETTING, APPROVED_SETTING),)))
    assert verifying.outcome() is Outcome.DONE
    assert verifying.files_calls() == []
    assert verifying.flow.module.placed == []
    [line] = verifying.verify_lines()
    assert touched_files.CHECK not in line.line
    assert len(verifying.kinds_check.seen) == 1


def test_with_no_commit_a_statement_off_the_list_fails(verifying):
    verifying.to_verify(Candidate(statement=((ItemKind.SETTING, OFF_SETTING),)))
    assert verifying.outcome() is Outcome.FAILED
    assert verifying.files_calls() == []


def test_with_no_commit_a_kinds_check_that_fails_fails(verifying):
    verifying.kinds_check.found = FAILS
    verifying.to_verify(Candidate(statement=((ItemKind.SETTING, APPROVED_SETTING),)))
    assert verifying.outcome() is Outcome.FAILED


def test_for_a_request_no_kind_check_applies_and_the_files_decide(asked_for):
    asked_for.to_the_check()
    assert asked_for.outcome() is Outcome.DONE
    assert asked_for.kinds_check.seen == []
    [line] = asked_for.verify_lines()
    assert kind_check.CHECK not in line.line
    assert statement.CHECK not in line.line


def test_a_candidate_of_another_round_isnt_read(verifying):
    flow = verifying.flow
    flow.run_to(Stage.PROPOSE)
    flow.record.add(verifying.proposed())
    flow.run_to(Stage.MAKE)
    flow.record.add(verifying.made(candidate(), round=2))
    flow.run_to(Stage.VERIFY)
    verifying.raised(MakesLineError)


def test_no_approved_version_raises_by_name(verifying):
    flow = verifying.flow
    flow.run_to(Stage.MAKE)
    flow.record.add(verifying.made(candidate()))
    flow.run_to(Stage.VERIFY)
    verifying.raised()


def test_the_stage_gives_the_same_back_for_the_same_given(verifying):
    flow = verifying.to_the_check()
    entries = flow.record.entries(flow.work)
    place = where_it_stands(flow.work, entries)
    assert place is not None
    given = given_to_a_stage(place, entries)
    stage = flow.stages[Stage.VERIFY]
    assert stage.run(given) == stage.run(given)


def test_a_version_that_may_touch_no_files_fails_a_touched_file(verifying):
    verifying.to_the_check(may_touch=WhatItMayTouch(((ItemKind.SETTING, APPROVED_SETTING),)))
    assert verifying.outcome() is Outcome.FAILED
