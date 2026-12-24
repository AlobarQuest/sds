"""Puts back what a container of SDS's lacks once Coolify has replaced it, for the client and the
landlord one settings file names. The timer the kit installs (`kit_timer`) runs it, and a person can
too, on the server, as root, from the root of this repository:

    .venv/bin/python deploy/server/put_back.py <settings file>

`kit_put_back` says what one pass does and never does. It gives way, and does nothing, while the kit
or another pass has the lock, and while a person has paused it:

    .venv/bin/python deploy/server/put_back.py --pause
    .venv/bin/python deploy/server/put_back.py --resume

A pause holds through a restart of the server, until it's resumed. It's back only once a pass that
was going has ended.

A pass prints one JSON line for its client: `said` is `put back`, `nothing needed`, or `couldn't
check`, with what it put back and restarted, by name, and the reason for each thing it couldn't.
`made` names what the landlord made new, for this pass or for one cut off before it placed it, and
`removed` each copy it removed. No line holds a secret or its hash. It exits 0 for passed, 1 for
failed, and 3 for couldn't check."""

import argparse
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from kit import the_servers_kit
from kit_derived import read_settings
from kit_lock import LOCK, Busy, held
from kit_put_back import put_back
from kit_run import EXIT_CODES, Kit, say
from kit_settings import KitSettings
from kit_timer import PASS_LIMIT, PAUSE, SYSTEMDS_LIMIT, is_paused, keep_last

from sds.checks.result import Answer
from sds.identity_and_secrets.time_limit import TimeLimit
from sds.instance.settings import SettingsRefusedError
from sds.landlord.replace_file import replace_file


def main(
    argv: Sequence[str],
    kit_for: Callable[[KitSettings], Kit] = the_servers_kit,
    user: Callable[[], int] = os.geteuid,
    lock: Path = LOCK,
    root: Path = Path("/"),
    limit: float = PASS_LIMIT,
    wait: float = SYSTEMDS_LIMIT,
) -> int:
    parser = argparse.ArgumentParser(prog="put_back.py", description="Put files back.")
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("settings", type=Path, nargs="?", help="this server's settings file")
    which.add_argument("--pause", action="store_true", help="do nothing until it's resumed")
    which.add_argument("--resume", action="store_true", help="end a pause")
    given = parser.parse_args(argv)
    if user() != 0:
        return _said(Answer.COULDNT_CHECK, "run it as root")
    try:
        if given.pause:
            return _pause(root, lock, wait)
        if given.resume:
            (root / PAUSE).unlink(missing_ok=True)
            return _said(Answer.PASSED, done="resumed")
        with held(lock):
            if is_paused(root):
                return _said(Answer.COULDNT_CHECK, "it's paused, so nothing was looked at")
            return _one_pass(given.settings, kit_for, root, limit)
    except Busy:
        # Not swallowed: said, and the timer's next pass tries again.
        return _said(Answer.COULDNT_CHECK, "the kit or another pass is going, so this one gave way")
    except OSError as error:
        # Not swallowed: said by its type, and nothing more is done.
        return _said(Answer.COULDNT_CHECK, f"a file couldn't be used: {type(error).__name__}")


def _pause(root: Path, lock: Path, wait: float) -> int:
    path = root / PAUSE
    path.parent.mkdir(parents=True, exist_ok=True)
    replace_file(path, b"")
    # Whatever goes on now looked before the pause, so it's waited for.
    try:
        with held(lock, wait):
            return _said(Answer.PASSED, done="paused")
    except Busy:
        # Not swallowed: said, with what holds from now on.
        reason = "it's paused from now on, but the kit or a pass is still going: wait for it to end"
        return _said(Answer.COULDNT_CHECK, reason)


def _one_pass(path: Path, kit_for: Callable[[KitSettings], Kit], root: Path, limit: float) -> int:
    try:
        settings = read_settings(path)
    except SettingsRefusedError as refusal:
        return _said(Answer.FAILED, "the settings are refused", problems=list(refusal.problems))
    kit, client = kit_for(settings), settings.name
    try:
        done = TimeLimit(limit).run(lambda: put_back(kit))
    except TimeoutError:
        # Not swallowed: said, and the pass isn't kept as one that finished. A file it placed with
        # no restart yet is marked, so the next pass restarts for it.
        return _said(Answer.COULDNT_CHECK, f"it ran past {limit:g} seconds", client=client)
    except Exception as error:
        # Not swallowed: said by the error's type alone, since its text can hold what it was given.
        return _said(Answer.COULDNT_CHECK, f"it stopped: {type(error).__name__}", client=client)
    keep_last(root, kit.clock(), done.answer, done.reason)
    return _said(
        done.answer,
        done.reason,
        client=client,
        said=done.said,
        put_back=done.put_back,
        restarted=done.restarted,
        made=done.made,
        removed=done.removed,
    )


def _said(answer: Answer, reason: str = "", **fields: object) -> int:
    say(run="put back", **fields, answer=answer.value, reason=reason)
    return EXIT_CODES[answer]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
