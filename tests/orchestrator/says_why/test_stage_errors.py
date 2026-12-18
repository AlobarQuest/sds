"""Each stage's own errors say why in SDS's fixed words: never the work, which the alert names
already, and never text a stage was given from outside its own code, such as an app's name. A
couldn't check says its case, which is a read's own fixed reason."""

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
CASE = "the reply's keys aren't the deploy's"

RAISED = {
    "Decide couldn't check": decide.CouldntCheckError(
        WORK, "the door can't be read", f": {OUTSIDE}"
    ),
    "Make's reply by a person": make.NotByTheModuleError(WORK, "the launch"),
    "Release can't put it live": NotReleasableError(WORK, NOTHING_MADE),
    "a backup not ready": NotReadyError(WORK, "Verify has no line in this round"),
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


COULDNT_CHECK = {
    "Make": make.CouldntCheckError(WORK, CASE, "the deploy"),
    "Release": release.CouldntCheckError(WORK, CASE, of="the deploy"),
    "Watch and report": watch.CouldntCheckError(WORK, CASE, "the deploy"),
}


@pytest.mark.parametrize(("stage", "error"), COULDNT_CHECK.items(), ids=COULDNT_CHECK.keys())
def test_a_stages_couldnt_check_says_its_case(stage, error):
    assert error.why == (f"{stage} couldn't check the deploy's reply, because {CASE}",)
