"""The runner: each pass runs the reporters, steps each work through the conveyor, and runs the
alarm, and the loop runs a pass on its schedule until it's told to end."""

import os
import signal
import threading
from urllib.parse import urlsplit

from structlog.testing import capture_logs

from sds.change_manager.sign_in_parts import CREDENTIAL_CHECK_PATH
from sds.instance.run import until_sigterm
from sds.instance.runner import Runner
from sds.orchestrator.entries import Called, Happened, Moved, Proposed, StageLine
from sds.orchestrator.stages import Stage


def kinds(record):
    return [type(entry) for entry in record.kept]


def test_one_pass_starts_work_steps_it_and_runs_the_alarm(wired, record, clock, hub):
    Runner(wired, clock).one_pass()
    stages = [entry.stage for entry in record.kept if type(entry) is Moved]
    assert stages == [Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE]
    assert kinds(record)[0] is Happened
    assert Proposed in kinds(record)
    assert [entry.stage for entry in record.kept if type(entry) is StageLine] == [
        Stage.INTAKE,
        Stage.PROPOSE,
    ]
    # Decide asks the client, whose approval nothing covers, and the alarm raises the wait.
    assert type(record.kept[-1]) is Called
    [alert] = hub.sent
    assert alert["title"].startswith("Work waiting for the client's approval at Decide")


def test_a_second_pass_adds_nothing_while_the_work_waits(wired, record, clock):
    runner = Runner(wired, clock)
    runner.one_pass()
    kept = list(record.kept)
    clock.later(60)
    runner.one_pass()
    assert record.kept == kept


def test_the_loop_runs_a_pass_each_period_until_it_is_told_to_end(wired, clock, registry):
    ending = threading.Event()
    passes = []
    runner = Runner(wired, clock, wait=lambda seconds: passes.append(seconds) or len(passes) > 2)
    runner.run(ending)
    assert passes == [wired.every] * 3
    # The first pass reads left-pad's latest release and its advisories, and asks Change Manager
    # whether its credential works. The others aren't due.
    asked = [urlsplit(sent.url).path == CREDENTIAL_CHECK_PATH for sent in registry.sent]
    assert (asked.count(False), asked.count(True)) == (2, 1)


def test_sigterm_ends_the_loop_after_the_pass_it_is_in(wired, clock, dependencies):
    previous = signal.getsignal(signal.SIGTERM)
    try:
        ending = until_sigterm()

        def npm_members():
            os.kill(os.getpid(), signal.SIGTERM)
            return tuple(dependencies.members)

        dependencies.npm_members = npm_members
        with capture_logs() as logs:
            Runner(wired, clock).run(ending)
        assert ending.is_set()
        assert [log["event"] for log in logs].count("a pass ran") == 1
        assert logs[-1]["event"] == "the runner ended"
    finally:
        signal.signal(signal.SIGTERM, previous)
