"""Rule 23 at Verify: a line, an error, and a call name checks, answers, and counts, and nothing a
check found. A path, a statement item, a reply's reason, and a check's own reasons and notes never
appear in them, on the list or off it. The commits in a call are made when the test runs, and the
record's screen keeps the call."""

import secrets

import pytest

from sds.checks.run_check import Found
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.files_changed_call import ASKED, reply
from sds.orchestrator.entries import Called, Outcome
from sds.propose.dependency import Dependency
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.record.secret_screen import screen
from tests.orchestrator.verify.conftest import (
    APPROVED_SETTING,
    NAME,
    REQUIRED,
    candidate,
    locked_answer,
)

MARK = f"zzverifymarker{secrets.token_hex(6)}"
ON_PATH = f"app/{MARK}-on.py"
OFF_PATH = f"app/{MARK}-off.py"
ON_ITEM = f"{MARK}_ON"
OFF_ITEM = f"{MARK}_OFF"
MAY_TOUCH = WhatItMayTouch(((ItemKind.FILE_PATH, ON_PATH), (ItemKind.SETTING, ON_ITEM)))
FOUND_WITH_MARKS = {
    "problems": Found(1, f"things {MARK}", problems=(MARK,), notes=(MARK,)),
    "unchecked": Found(1, f"things {MARK}", unchecked=(MARK,), notes=(MARK,)),
    "notes": Found(1, f"things {MARK}", notes=(MARK,)),
}


def commits():
    return secrets.token_hex(20), secrets.token_hex(20)


def what_the_stage_said(verifying):
    """The text of Verify's calls and lines."""
    texts = [entry.call.ask for entry in verifying.files_calls()]
    texts += [entry.line for entry in verifying.verify_lines()]
    return texts


@pytest.mark.parametrize("paths", [{ON_PATH}, {ON_PATH, OFF_PATH}])
@pytest.mark.parametrize(
    "statement", [((ItemKind.SETTING, ON_ITEM),), ((ItemKind.SETTING, OFF_ITEM),)]
)
@pytest.mark.parametrize("found", ["problems", "notes"])
def test_rule_23_no_line_or_call_repeats_what_a_check_found(verifying, paths, statement, found):
    base, commit = commits()
    verifying.paths = frozenset(paths)
    verifying.kinds_check.found = FOUND_WITH_MARKS[found]
    verifying.to_the_check(candidate(commit, base, statement), may_touch=MAY_TOUCH)
    assert verifying.outcome() in (Outcome.DONE, Outcome.FAILED)
    said = what_the_stage_said(verifying)
    assert len(said) == 2
    assert not [text for text in said if MARK in text]


@pytest.mark.parametrize("paths", [{ON_PATH}, {ON_PATH, f"../{MARK}"}])
def test_rule_23_no_error_repeats_what_a_check_found(verifying, paths):
    base, commit = commits()
    verifying.paths = frozenset(paths)
    verifying.kinds_check.found = FOUND_WITH_MARKS["unchecked"]
    verifying.to_the_check(candidate(commit, base, ((ItemKind.SETTING, ON_ITEM),)), MAY_TOUCH)
    raised = verifying.raised()
    assert MARK not in str(raised)
    assert not [text for text in what_the_stage_said(verifying) if MARK in text]


def test_rule_23_no_error_repeats_a_replys_text(verifying):
    base, commit = commits()
    said = reply(base, commit, GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason=MARK))
    verifying.read = said[:-1] + f',"reason":"{MARK}"}}'
    verifying.to_the_check(candidate(commit, base), MAY_TOUCH)
    assert MARK in verifying.replies()[0].reply.data
    assert MARK not in str(verifying.raised())


def test_rule_23_the_line_counts_what_each_check_examined(verifying):
    verifying.to_the_check(candidate(statement=((ItemKind.SETTING, APPROVED_SETTING),)))
    verifying.outcome()
    [line] = verifying.verify_lines()
    assert line.line.count("(1 examined)") == 4
    assert line.line.count(f"({len(REQUIRED)} examined)") == 1


def test_rule_23_the_screen_keeps_the_call_with_commits_made_now(verifying):
    base, commit = commits()
    verifying.to_verify(candidate(commit, base), MAY_TOUCH)
    verifying.flow.step()
    [called] = verifying.flow.of(Called)[-1:]
    screen(called)
    assert commit in called.call.ask


MARKED_NAME = f"@{MARK}/left-pad"
MARKED_OLD = f"1.2.3-{MARK}"
MARKED_NEW = f"1.4.0-{MARK}"
MARKED_OTHER = f"1.9.0-{MARK}"
MARKED_READS = {
    "as approved": (MARKED_OLD, MARKED_NEW),
    "another version at the base": (MARKED_OTHER, MARKED_NEW),
    "another version at the commit": (MARKED_OLD, MARKED_OTHER),
    "not there": (Read.NOT_THERE, Read.NOT_THERE),
}


def what_the_update_said(updating):
    """The text of Verify's lines, and of its calls but the locked version read's ask, which holds
    the dependency's name to ask for it."""
    texts = [entry.call.ask for entry in updating.files_calls()]
    texts += [entry.line for entry in updating.verify_lines()]
    return texts


@pytest.mark.parametrize(("at_base", "at_commit"), MARKED_READS.values(), ids=MARKED_READS)
def test_rule_23_no_line_repeats_a_dependencys_name_or_version(updating, at_base, at_commit):
    base, commit = commits()
    updating.dependency = Dependency(name=MARKED_NAME, old=MARKED_OLD, new=MARKED_NEW)
    updating.at_base, updating.at_commit = at_base, at_commit
    updating.to_the_checks(candidate(commit, base))
    assert updating.outcome() in (Outcome.DONE, Outcome.FAILED)
    said = what_the_update_said(updating)
    assert len(said) == 2
    assert not [text for text in said if MARK in text]


def test_rule_23_no_error_repeats_a_dependencys_name_or_version(updating):
    base, commit = commits()
    updating.dependency = Dependency(name=MARKED_NAME, old=MARKED_OLD, new=MARKED_NEW)
    updating.at_base, updating.at_commit = Read.COULDNT_CHECK, MARKED_NEW
    updating.to_the_checks(candidate(commit, base))
    updating.through_the_tries()
    assert MARK not in str(updating.raised())
    assert not [text for text in what_the_update_said(updating) if MARK in text]


def test_rule_23_no_error_repeats_a_name_that_isnt_npms_form(updating):
    base, commit = commits()
    updating.dependency = Dependency(name=f"{MARK} left-pad", old=MARKED_OLD, new=MARKED_NEW)
    flow = updating.to_verify(candidate(commit, base))
    for _ in range(4):
        flow.step()
    assert MARK not in str(updating.raised())
    assert updating.locked_calls() == []
    assert not [text for text in what_the_update_said(updating) if MARK in text]


def test_rule_23_no_error_repeats_a_locked_version_replys_text(updating):
    base, commit = commits()
    said = locked_answer(name=NAME, base=base, commit=commit)
    updating.locked = said[:-1] + f',"reason":"{MARK}"}}'
    updating.to_the_checks(candidate(commit, base))
    assert MARK in updating.replies()[1].reply.data
    assert MARK not in str(updating.raised())
