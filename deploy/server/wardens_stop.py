"""Sets or clears one client's Warden's stop (rule 35), on the server, as root, from the root of
this repository:

    .venv/bin/python deploy/server/wardens_stop.py stop <client>
    .venv/bin/python deploy/server/wardens_stop.py clear <client>

It takes the client's name and no settings file, so a bad file never holds up a stop. It writes the
server's switch first, which a new container of the instance gets, and then the container that's
there (`kit_stop`). Nothing else clears a stop: not the kit, not a pass, and not a deploy.

It prints one JSON line, and exits 0 for passed, 1 for failed, and 3 for couldn't check. When a stop
answers couldn't check, `switch` says whether the server's switch holds it. One the server's switch
can't be given still goes into the container that's there."""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from kit_derived import DOCKER_SOCKET, SETTINGS_FOLDER, Names
from kit_run import EXIT_CODES, StopRun, say
from kit_server import Server
from kit_settings import CLIENT_NAME
from kit_stop import StopSwitch

from sds.checks.result import Answer
from sds.instance.wardens_stop import CLEAR, STOP
from sds.landlord.vendors import VendorFailed


def main(
    argv: Sequence[str],
    server: Server | None = None,
    root: Path = Path("/"),
    user: int | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="wardens_stop.py", description="The Warden's stop.")
    parser.add_argument("what", choices=(STOP, CLEAR))
    parser.add_argument("client", help="the client's name, as its settings file gives it")
    given = parser.parse_args(argv)
    if (os.geteuid() if user is None else user) != 0:
        return _said(given, Answer.COULDNT_CHECK, "run it as root")
    names = Names(given.client)
    folder = root / SETTINGS_FOLDER / given.client
    if CLIENT_NAME.fullmatch(given.client) is None or not folder.is_dir():
        return _said(given, Answer.FAILED, "the kit has put no client of that name on this server")
    switch = StopSwitch(server or Server(DOCKER_SOCKET), names.instance, folder)
    try:
        written = switch.stop() if given.what == STOP else switch.clear()
    except (StopRun, VendorFailed) as error:
        # Not swallowed: said, with what the server's switch holds now.
        holds = CLEAR if switch.is_clear_here() else STOP
        reason = f"{error}: run this again"
        return _said(given, Answer.COULDNT_CHECK, reason, switch=holds)
    container = "written" if written else "not there: its next one gets this"
    return _said(given, Answer.PASSED, switch=given.what, container=container)


def _said(given: argparse.Namespace, answer: Answer, reason: str = "", **fields: object) -> int:
    say(run=given.what, client=given.client, **fields, answer=answer.value, reason=reason)
    return EXIT_CODES[answer]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
