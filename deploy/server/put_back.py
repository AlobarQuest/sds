"""Puts back what a container of SDS's lacks once Coolify has replaced it, for the landlord and for
each client on the server, or for the one client whose settings file is given. The timer the kit
installs (`kit_timer`) runs the first, and a person can run either, on the server, as root, from the
root of this repository:

    .venv/bin/python deploy/server/put_back.py --all
    .venv/bin/python deploy/server/put_back.py <settings file>

Each client's pass is a process of its own, with its own settings file, turn at the lock, time
limit, and line, so one that fails holds up no other, and one past its limit ends and changes
nothing more. Between two, a run of the kit that waits takes its turn.

`kit_put_back` says what one pass does and never does. It gives way, and does nothing, while the kit
or another pass has the lock, and while a person has paused it:

    .venv/bin/python deploy/server/put_back.py --pause
    .venv/bin/python deploy/server/put_back.py --resume

A pause holds through a restart of the server, until it's resumed. It's back only once a pass that
was going has ended.

A pass prints one JSON line, for its client: `said` is `put back`, `nothing needed`, or `couldn't
check`, with what it put back and restarted, by name, and the reason for each thing it couldn't.
`made` names what the landlord made new, for this pass or for one cut off before it placed it, and
`removed` each copy it removed. No line holds a secret or its hash. It exits 0 for passed, 1 for
failed, and 3 for couldn't check, and for several clients by the worst of them."""

import argparse
import os
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import Final

from kit import the_servers_kit
from kit_clients import places, settings_file
from kit_derived import read_settings
from kit_lock import LOCK, LOOK_EVERY, Busy, held
from kit_put_back import put_back
from kit_run import EXIT_CODES, Kit, say
from kit_settings import KitSettings
from kit_timer import ENDS_WITHIN, EVERY_CLIENT, PASS_LIMIT, PAUSE, is_paused, keep_last

from sds.checks.result import Answer, Result, combine
from sds.identity_and_secrets.time_limit import TimeLimit
from sds.instance.settings import SettingsRefusedError
from sds.landlord.replace_file import replace_file

# Longer than a run of the kit that waits goes between two looks at the lock.
BETWEEN: Final = 2 * LOOK_EVERY
SCRIPT: Final = Path(__file__)
ANSWER_OF: Final = {code: answer for answer, code in EXIT_CODES.items()}


def in_a_process(client: str, file: Path) -> Answer:
    """The client's pass, by a process of its own that says its line. None outlives its time."""
    command = (sys.executable, str(SCRIPT), str(file), "--client", client)
    try:
        code = subprocess.run(command, timeout=ENDS_WITHIN, check=False).returncode
    except subprocess.TimeoutExpired:
        # Not swallowed: said, and the process is killed by then.
        return _said(Answer.COULDNT_CHECK, "it didn't end, so it was killed", client=client)
    if code not in ANSWER_OF:
        return _said(Answer.COULDNT_CHECK, f"it ended with exit code {code}", client=client)
    return ANSWER_OF[code]


def main(
    argv: Sequence[str],
    kit_for: Callable[[KitSettings], Kit] = the_servers_kit,
    user: Callable[[], int] = os.geteuid,
    lock: Path = LOCK,
    root: Path = Path("/"),
    limit: float = PASS_LIMIT,
    wait: float = ENDS_WITHIN,
    between: float = BETWEEN,
    a_pass: Callable[[str, Path], Answer] = in_a_process,
) -> int:
    parser = argparse.ArgumentParser(prog="put_back.py", description="Put files back.")
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("settings", type=Path, nargs="?", help="one client's settings file")
    which.add_argument(EVERY_CLIENT, action="store_true", help="a pass for each client")
    which.add_argument("--pause", action="store_true", help="do nothing until it's resumed")
    which.add_argument("--resume", action="store_true", help="end a pause")
    parser.add_argument("--client", default="", help="refuse a settings file of any other client")
    given = parser.parse_args(argv)
    if user() != 0:
        return EXIT_CODES[_said(Answer.COULDNT_CHECK, "run it as root")]
    if given.pause:
        return EXIT_CODES[_or_said(lambda: _pause(root, lock, wait))]
    if given.resume:
        return EXIT_CODES[_or_said(lambda: _resume(root))]
    if not given.all:
        client = given.client
        turn = _or_said(lambda: _turn(client, given.settings, kit_for, root, lock, limit), client)
        return EXIT_CODES[turn]
    answers = []
    for client, place in places(root).items():
        if answers:
            time.sleep(between)
        whole = partial(_the_clients, client, place, a_pass)
        answers.append(_or_said(whole, client))
    if not answers:
        return EXIT_CODES[_said(Answer.COULDNT_CHECK, "the kit has put no client on this server")]
    reason = "its line says why"
    passes = [Result("a pass", each, "" if each is Answer.PASSED else reason) for each in answers]
    return EXIT_CODES[combine("passes", passes).answer]


def _the_clients(client: str, place: Path, a_pass: Callable[[str, Path], Answer]) -> Answer:
    return a_pass(client, settings_file(place))


def _or_said(act: Callable[[], Answer], client: str = "") -> Answer:
    """What `act` answers, or couldn't check, said, when it gave way or couldn't use a file."""
    try:
        return act()
    except Busy:
        # Not swallowed: said, and the timer's next pass tries again.
        reason = "the kit or another pass is going, so this one gave way"
    except OSError as error:
        # Not swallowed: said by its type, and nothing more is done.
        reason = f"a file couldn't be used: {type(error).__name__}"
    except Exception as error:
        # Not swallowed: said by the error's type alone, since its text can hold what it was given.
        reason = f"it stopped: {type(error).__name__}"
    return _said(Answer.COULDNT_CHECK, reason, client=client)


def _turn(
    client: str,
    path: Path,
    kit_for: Callable[[KitSettings], Kit],
    root: Path,
    lock: Path,
    limit: float,
) -> Answer:
    """One pass, while it alone has the lock. With no `client`, it's for the one the file names."""
    with held(lock):
        if is_paused(root):
            reason = "it's paused, so nothing was looked at"
            return _said(Answer.COULDNT_CHECK, reason, client=client)
        try:
            settings = read_settings(path)
        except SettingsRefusedError as refusal:
            problems, reason = list(refusal.problems), "the settings are refused"
            return _said(Answer.FAILED, reason, client=client, problems=problems)
        if client not in ("", settings.name):
            return _said(Answer.FAILED, "its settings file is another client's", client=client)
        return _one_pass(kit_for(settings), root, limit)


def _resume(root: Path) -> Answer:
    (root / PAUSE).unlink(missing_ok=True)
    return _said(Answer.PASSED, done="resumed")


def _pause(root: Path, lock: Path, wait: float) -> Answer:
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


def _one_pass(kit: Kit, root: Path, limit: float) -> Answer:
    client = kit.settings.name
    try:
        done = TimeLimit(limit).run(lambda: put_back(kit))
    except TimeoutError:
        # Not swallowed: said, and the pass isn't kept as one that finished. A file it placed with
        # no restart yet is marked, so the next pass restarts for it.
        return _said(Answer.COULDNT_CHECK, f"it ran past {limit:g} seconds", client=client)
    except Exception as error:
        # Not swallowed: said by the error's type alone, since its text can hold what it was given.
        return _said(Answer.COULDNT_CHECK, f"it stopped: {type(error).__name__}", client=client)
    keep_last(root, client, kit.clock(), done.answer, done.reason)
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


def _said(answer: Answer, reason: str = "", **fields: object) -> Answer:
    say(run="put back", **fields, answer=answer.value, reason=reason)
    return answer


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
