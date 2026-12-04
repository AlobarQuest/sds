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
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.record.secret_screen import screen
from tests.orchestrator.verify.conftest import APPROVED_SETTING, candidate

MARK = f"zz-verify-marker-{secrets.token_hex(6)}"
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
    assert line.line.count("(1 examined)") == 3


def test_rule_23_the_screen_keeps_the_call_with_commits_made_now(verifying):
    base, commit = commits()
    verifying.to_verify(candidate(commit, base), MAY_TOUCH)
    verifying.flow.step()
    [called] = verifying.flow.of(Called)[-1:]
    screen(called)
    assert commit in called.call.ask
