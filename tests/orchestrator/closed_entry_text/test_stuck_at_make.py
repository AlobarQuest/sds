"""Work closed while it's stuck at Make: its `Closed` entry, Make's account (D-151), says what was
made, then what the stuck line said, read again from the reply the stuck entry names, in fixed
words. Make's own stage runs, so the stuck line is the stage's."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Retried
from sds.orchestrator.stages import Stage
from tests.make.stage.conftest import (
    CLOSE,
    CLOSE_ANSWERS,
    INSTALL,
    MARKER,
    PART,
    RUN_ANSWERS,
    WRITE,
    WRITE_ANSWERS,
    Making,
    after_retry,
)
from tests.orchestrator.closed_entry_text.conftest import NOTHING_MADE, close, ended
from tests.orchestrator.make_part.conftest import THE_MEMBER, MakingFlow, Reader, gives

INSTALL_FAILED = f"{NOTHING_MADE}; the install failed, so the work is stuck at Make"
COMMIT_GONE = (
    f"{NOTHING_MADE}; the launch was gone before the round's commit was written, so the work is "
    "stuck at Make"
)
UNWRITABLE = (
    f"{NOTHING_MADE}; the launch's files couldn't be written as a commit, so the work is stuck "
    "at Make"
)


def stuck_at_make(set_up, calls):
    making = Making(MakingFlow(Reader(gives(THE_MEMBER, PART))))
    flow = making.to_make()
    set_up(making)
    making.asked_and_replied(calls)
    assert flow.step().kind is StepKind.STUCK
    return making


CASES = {
    "the install failed": (lambda m: m.runs.update({INSTALL: RUN_ANSWERS["failed"]}), 4),
    "the close found the launch gone": (
        lambda m: m.closes.update({CLOSE: CLOSE_ANSWERS["gone"]}),
        5,
    ),
    "the write found a symlink": (
        lambda m: m.writes.update({WRITE: WRITE_ANSWERS["unwritable"]}),
        6,
    ),
}
ACCOUNTS = {
    "the install failed": INSTALL_FAILED,
    "the close found the launch gone": COMMIT_GONE,
    "the write found a symlink": UNWRITABLE,
}


@pytest.mark.parametrize("case", list(CASES))
def test_closing_work_stuck_at_make_gives_the_account_with_the_stuck_line(case):
    set_up, calls = CASES[case]
    flow = stuck_at_make(set_up, calls).flow
    close(flow)
    account = ended(flow).account
    assert account == ACCOUNTS[case]
    assert MARKER not in account


def test_after_the_wardens_retry_the_account_reads_the_retried_calls_stuck_reply():
    making = stuck_at_make(*CASES["the install failed"])
    flow = making.flow
    flow.record.add(
        Retried(
            work=flow.work,
            stage=Stage.MAKE,
            round=1,
            by=flow.warden,
            at=flow.now,
            call_name=INSTALL,
        )
    )
    making.runs[after_retry(INSTALL, 1)] = RUN_ANSWERS["failed"]
    making.asked_and_replied(2)
    assert flow.step().kind is StepKind.STUCK
    close(flow)
    assert ended(flow).account == INSTALL_FAILED
