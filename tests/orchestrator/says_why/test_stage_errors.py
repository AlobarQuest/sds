"""Each stage's own errors say why in SDS's fixed words: never the work, which the alert names
already, and never text a stage was given from outside its own code, such as a reply's reason or an
app's name."""

import pytest

from sds.decide import stage as decide
from sds.make import errors as make
from sds.orchestrator.says_why import SaysWhyError
from sds.orchestrator.this_round import MakesLineError
from sds.propose.stage import OtherWorkNotSettledError
from sds.release import calls as release
from sds.release.backup import NotReadyError
from sds.release.stage import NOTHING_MADE, NotReleasableError
from sds.watch_and_report import calls as watch
from sds.watch_and_report.restart import StillDownError
from sds.watch_and_report.revert import NoMemberError

WORK = "zz-work-7"
OUTSIDE = "zz-outside-text"

RAISED = {
    "Decide couldn't check": decide.CouldntCheckError(
        WORK, "the door can't be read", f": {OUTSIDE}"
    ),
    "Make couldn't check": make.CouldntCheckError(WORK, OUTSIDE, "the launch"),
    "Make's reply by a person": make.NotByTheModuleError(WORK, "the launch"),
    "Release couldn't check": release.CouldntCheckError(WORK, OUTSIDE, of="the deploy"),
    "Release can't put it live": NotReleasableError(WORK, NOTHING_MADE),
    "a backup not ready": NotReadyError(WORK, "Verify has no line in this round"),
    "Watch and report couldn't check": watch.CouldntCheckError(WORK, OUTSIDE, "the deploy"),
    "an app still down": StillDownError(WORK, OUTSIDE),
    "a rollback with no member": NoMemberError(WORK),
    "Make's line and its candidate": MakesLineError(WORK, 2, None, made=True),
    "Propose's other work": OtherWorkNotSettledError(WORK),
}


@pytest.mark.parametrize("error", RAISED.values(), ids=RAISED.keys())
def test_a_stages_error_says_why_in_fixed_words_never_the_work_or_outside_text(error):
    assert isinstance(error, SaysWhyError)
    assert error.why
    assert all(reason.strip() for reason in error.why)
    assert WORK not in str(error.why)
    assert OUTSIDE not in str(error.why)
    assert WORK in str(error)
