"""How each command that takes over or moves an app runs, `take_over`'s, `move_app`'s, and
`move_build`'s: one at a time, ended by a request to end as by Ctrl-C, and with one of three
answers, each its own exit code."""

import argparse
import fcntl
import signal
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final, NoReturn

from sds.checks.result import Answer, Result
from sds.landlord.logs import log
from sds.landlord.state_files import TAKE_OVER_LOCK

EXIT_CODES: Final = {Answer.PASSED: 0, Answer.FAILED: 1, Answer.COULDNT_CHECK: 3}


class CouldntCheck(Exception):
    """The command can't go on. The message says why, and gives no value."""


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise CouldntCheck(message)


@contextmanager
def ended_by_signals() -> Iterator[None]:
    """Takes a request to end as Ctrl-C, so that what a run has to undo is undone first."""

    def interrupt(number: int, frame: object) -> NoReturn:
        raise KeyboardInterrupt

    before = {each: signal.signal(each, interrupt) for each in (signal.SIGTERM, signal.SIGHUP)}
    try:
        yield
    finally:
        for each, handler in before.items():
            signal.signal(each, handler)


@contextmanager
def alone(state: Path) -> Iterator[None]:
    """Holds the takeover's lock, which another run of any of these commands would hold. It's the
    first of the locks a move takes: then the moves' records' (`moves.moves_held`), then the
    list's."""
    try:
        lock = (state / TAKE_OVER_LOCK).open("a")
    except OSError as error:
        raise CouldntCheck(f"the lock can't be opened: {type(error).__name__}") from None
    with lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise CouldntCheck("another one is running; run it again once that ends") from None
        yield


def ended(event: str, result: Result) -> int:
    """Logs the answer in the run's last line; its exit code."""
    log(event, answer=result.answer.value, reason=result.reason, examined=result.examined)
    return EXIT_CODES[result.answer]
