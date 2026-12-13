"""Make gives the work out as stuck, naming the reply that holds why, on: the toolchain module's no
manifest or refusal; the landlord's ended or refused start; the run gone or refused; and an install
that finished with an exit code other than 0, or timed out. Each line is fixed words in SDS's own
terms (D-165), and none says the update can't be applied."""

import pytest

from sds.make.stage import (
    INSTALL_FAILED_LINE,
    INSTALL_TIMED_OUT_LINE,
    LANDLORD_REFUSED_LINE,
    LAUNCH_GONE_LINE,
    MANIFEST_REFUSED_LINE,
    NO_MANIFEST_LINE,
)
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import Returned
from tests.make.stage.conftest import (
    FORM_ANSWERS,
    HEAD_COULDNT,
    HEAD_READ,
    INSTALL,
    RUN_ANSWERS,
    SPEC_FORM,
    START_ANSWERS,
    START_CALL,
    AtMake,
    asked_again,
    finished,
    form_reply,
    head_reply,
    run_reply,
    start_reply,
    try_of,
)

LINES = (
    NO_MANIFEST_LINE,
    MANIFEST_REFUSED_LINE,
    LAUNCH_GONE_LINE,
    LANDLORD_REFUSED_LINE,
    INSTALL_FAILED_LINE,
    INSTALL_TIMED_OUT_LINE,
)


def stuck(at, name):
    returned = at.run()
    assert returned == Returned(Outcome.STUCK, returned.line, stuck_on=name)
    return returned.line


@pytest.mark.parametrize(
    ("answer", "line"),
    [("no manifest", NO_MANIFEST_LINE), ("refused", MANIFEST_REFUSED_LINE)],
)
def test_the_spec_forms_refusal_is_stuck_on_its_reply(answer, line):
    at = AtMake().to_the_spec_form().reply(SPEC_FORM, form_reply(FORM_ANSWERS[answer]))
    assert stuck(at, SPEC_FORM) == line


@pytest.mark.parametrize(
    ("answer", "line"), [("ended", LAUNCH_GONE_LINE), ("refused", LANDLORD_REFUSED_LINE)]
)
def test_the_starts_ended_or_refused_is_stuck_on_its_reply(answer, line):
    at = AtMake().to_the_start().reply(START_CALL, start_reply(START_ANSWERS[answer]))
    assert stuck(at, START_CALL) == line


@pytest.mark.parametrize(
    ("answer", "line"),
    [
        ("gone", LAUNCH_GONE_LINE),
        ("refused", LANDLORD_REFUSED_LINE),
        ("failed", INSTALL_FAILED_LINE),
        ("timed out", INSTALL_TIMED_OUT_LINE),
    ],
)
def test_the_runs_answer_is_stuck_on_its_reply(answer, line):
    at = AtMake().to_the_install().reply(INSTALL, run_reply(RUN_ANSWERS[answer]))
    assert stuck(at, INSTALL) == line


@pytest.mark.parametrize("exit_code", [1, 2, 127, 255])
def test_any_exit_code_but_0_is_a_failed_install(exit_code):
    at = AtMake().to_the_install().reply(INSTALL, run_reply(finished(exit_code)))
    assert stuck(at, INSTALL) == INSTALL_FAILED_LINE


def test_a_refusal_after_a_couldnt_check_try_is_stuck_on_the_later_try():
    at = AtMake().to_the_start()
    at.reply(START_CALL, start_reply(START_ANSWERS["couldn't check"]))
    at.reply(try_of(START_CALL, 2), start_reply(START_ANSWERS["refused"]))
    assert stuck(at, try_of(START_CALL, 2)) == LANDLORD_REFUSED_LINE


def test_a_failed_install_after_the_run_was_running_is_stuck_on_the_later_ask():
    at = AtMake().to_the_install().reply(INSTALL, run_reply(RUN_ANSWERS["running"]))
    at.reply(asked_again(INSTALL, 2), run_reply(RUN_ANSWERS["failed"]))
    assert stuck(at, asked_again(INSTALL, 2)) == INSTALL_FAILED_LINE


def test_the_head_read_has_no_stuck_answer():
    at = AtMake().reply(HEAD_READ, HEAD_COULDNT)
    assert at.run().outcome is Outcome.CALL
    assert AtMake().reply(HEAD_READ, head_reply()).run().outcome is Outcome.CALL


@pytest.mark.parametrize("line", LINES)
def test_no_line_says_the_update_cant_be_applied(line):
    assert "can't be applied" not in line
    assert "cannot" not in line
    assert line.endswith("so the work is stuck at Make")
