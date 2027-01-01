"""Rotates every client's secrets (rule 12), on the server, as root, from the root of this
repository, one client at a time:

    .venv/bin/python deploy/server/rotate_every_client.py --by "<the Warden's name>"
    .venv/bin/python deploy/server/rotate_every_client.py --by "<name>" --ask <the ask's name>

It takes the clients the kit has put on this server, in order of name, and for each the secrets SDS
rotates itself (`ROTATED`), which the client's instance has to say are its own list too. It asks the
instance for one secret's rotation (`sds-rotate-secret`), looks again until that has ended, and then
goes to the next secret, and then to the next client. The instance does the rotation, under house
rule 2. Each command names the client, and an instance whose settings are another's refuses it.
Each look is a command of its own, so an instance that restarts is looked at again, until the
secret's time limit.

It stops at the first secret that isn't rotated, whether that failed, couldn't be checked, or ran
past the limit, and starts nothing after it. No look starts in the limit's last seconds, or after
it, and a command is given no more than the time that's left. Docker holds each wait for output to
that, and not the whole command, so a reply can still come late. One that says the rotation ended
counts: it's the record's.

It asks nothing of a client whose Warden's stop is set, and stops there (rule 35). It reads the
server's switch before each ask, after each look that didn't show the end, and once more before it
goes on to the next client. So a stop set during a client's last secret holds back the next client
too, even when that secret was rotated, and is said to be. A rotation under way is the instance's
to stop: the run only ends its wait, and names the rotation.

The second form goes on with a run that stopped: its lines give the ask's name. What was rotated
since that ask is found, and not rotated again (rule 21). With no name, it's a new ask.

It never holds the kit's lock, so the put-back pass goes on while it waits. A lock of its own keeps
two runs apart.

It prints one JSON line for each client: `rotated`, `failed`, `couldn't check`, or `not reached`,
with each secret's outcome and its rotation's name in the record. Then it prints one for the run,
which names each client not reached, and the secrets SDS doesn't rotate. No line holds a secret or a
secret's ID (rule 23). It exits 0 when every client's are rotated, 1 when one failed, and 3 when it
couldn't check, as with no client on the server. `docs/operations/server-run.md` says what to do for
each."""

import argparse
import os
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Final

from kit_clients import places
from kit_derived import DOCKER_SOCKET, SETTINGS_FOLDER, Names
from kit_lock import Busy, held
from kit_record import SETTINGS_FILE
from kit_run import EXIT_CODES, say
from kit_server import Server
from kit_stop import StopSwitch

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import CLIENTS_SECRETS, ROTATED, WARDENS_SECRETS
from sds.identity_and_secrets.rotation_record import Stands
from sds.instance.rotation_shown import RotationShown, shown_from
from sds.intake.wardens_ask import asked_at, name_of
from sds.landlord.vendors import VendorFailed

LOCK: Final = Path("/run/lock/sds-rotate-every-client.lock")
COMMAND: Final = "/app/.venv/bin/sds-rotate-secret"
# Seconds for one secret. A rotation takes about five minutes, and may first wait for another of its
# secret, or go round again.
LIMIT: Final = 1800.0
LOOK_EVERY: Final = 10.0
# A look with fewer seconds left than this isn't started: it couldn't end in them.
LEAST_LOOK: Final = 10.0
# Seconds for one command: an ask reads every rotation the record holds.
COMMAND_LIMIT: Final = 300.0
SAID_CAP: Final = 64 * 1024
# The exit codes that no later look would change: a refusal, and a command that can't be run.
FOR_GOOD: Final = {
    2: "the instance refused the command: its settings may be another client's, or its release"
    " another",
    126: "the instance can't run the command",
    127: "the instance doesn't have the command, so its release is older than this",
}


class Outcome(Enum):
    ROTATED = "rotated"
    FAILED = Answer.FAILED.value
    COULDNT_CHECK = Answer.COULDNT_CHECK.value
    NOT_REACHED = "not reached"


OUTCOME_OF: Final = {
    Stands.ROTATED: Outcome.ROTATED,
    Stands.FAILED: Outcome.FAILED,
}


@dataclass(frozen=True)
class OneSecret:
    """What came of one secret, and its rotation's name in the record, once it's known."""

    secret: str
    outcome: Outcome
    work: str = ""
    reason: str = ""


@dataclass(frozen=True)
class OneClient:
    client: str
    secrets: Sequence[OneSecret]

    @property
    def stands_by(self) -> OneSecret:
        """The secret that says how the client stands: the first that isn't rotated, if any."""
        return next((e for e in self.secrets if e.outcome is not Outcome.ROTATED), self.secrets[-1])

    @property
    def outcome(self) -> Outcome:
        return self.stands_by.outcome


class NothingShown(Exception):
    """The instance didn't show the rotation. The message says why, and holds nothing the instance
    printed. `for_good` is whether looking again is no use."""

    def __init__(self, reason: str, *, for_good: bool = False) -> None:
        super().__init__(reason)
        self.for_good = for_good


@dataclass(frozen=True)
class Run:
    """One run: every client under one ask, by one Warden."""

    server: Server
    root: Path
    ask: str
    by: str
    limit: float
    now: Callable[[], float]
    sleep: Callable[[float], None]

    def every_client(self, clients: Sequence[str]) -> list[OneClient]:
        """Each client's outcome, said as soon as it's known. Those after the first that isn't
        rotated, or whose stop is set by the time it is, aren't reached."""
        done: list[OneClient] = []
        is_reached = True
        for client in clients:
            found = OneClient(client, self._secrets(client, is_reached))
            self._say(found)
            done.append(found)
            is_reached = found.outcome is Outcome.ROTATED and self._is_clear(client)
        return done

    def _say(self, found: OneClient) -> None:
        secrets = [
            {
                "secret": each.secret,
                "answer": each.outcome.value,
                "work": each.work,
                "reason": each.reason,
            }
            for each in found.secrets
        ]
        answer, reason = found.outcome.value, found.stands_by.reason
        _say(ask=self.ask, client=found.client, answer=answer, reason=reason, secrets=secrets)

    def _secrets(self, client: str, is_reached: bool) -> list[OneSecret]:
        found: list[OneSecret] = []
        for secret in ROTATED:
            if is_reached:
                found.append(self._or_said(client, secret))
                is_reached = found[-1].outcome is Outcome.ROTATED
            else:
                found.append(OneSecret(secret, Outcome.NOT_REACHED))
        return found

    def _or_said(self, client: str, secret: str) -> OneSecret:
        try:
            return self._rotated(client, secret)
        except Exception as error:
            # Not swallowed: said by the error's type alone, since its text can hold what it was
            # given, and the run stops here.
            reason = f"it stopped: {type(error).__name__}"
            return OneSecret(secret, Outcome.COULDNT_CHECK, reason=reason)

    def _rotated(self, client: str, secret: str) -> OneSecret:
        """Asks for the secret's rotation, and looks until it ends or the limit has passed."""
        end, work, why = self.now() + self.limit, "", ""
        while (left := end - self.now()) >= LEAST_LOOK:
            if not work and not self._is_clear(client):
                return OneSecret(secret, Outcome.COULDNT_CHECK, reason=Stands.STOPPED.value)
            try:
                shown = self._look(client, secret, work, min(COMMAND_LIMIT, left))
            except NothingShown as error:
                # Not swallowed: said here, or once the limit has passed.
                why = str(error)
                if error.for_good:
                    return OneSecret(secret, Outcome.COULDNT_CHECK, work, why)
            else:
                work, why = shown.work, shown.why
                if shown.stands in OUTCOME_OF:
                    return OneSecret(secret, OUTCOME_OF[shown.stands], work, why)
            # Only the server's switch ends the wait. An instance whose container was replaced has
            # none until the put-back pass gives it the server's, so one that says it's stopped is
            # looked at again. One that doesn't have the server's stop yet may say that it goes on.
            if not self._is_clear(client):
                return OneSecret(secret, Outcome.COULDNT_CHECK, work, Stands.STOPPED.value)
            self.sleep(LOOK_EVERY)
        late = f"it didn't end within {self.limit / 60:g} minutes: {why}"
        return OneSecret(secret, Outcome.COULDNT_CHECK, work, late)

    def _is_clear(self, client: str) -> bool:
        """What the server's switch says. The instance reads its own before it takes an ask, so it
        starts nothing under a stop in either."""
        folder = self.root / SETTINGS_FOLDER / client
        return StopSwitch(self.server, Names(client).instance, folder).is_clear_here()

    def _look(self, client: str, secret: str, work: str, seconds: float) -> RotationShown:
        """What the instance shows of the rotation `work`, or, when it isn't known yet, of the one
        the ask starts or finds. `seconds` is the command's time limit. Raises `NothingShown`."""
        whose = ("--settings", SETTINGS_FILE, "--client", client)
        if work:
            asked = ("show", *whose, "--work", work)
        else:
            asked = ("ask", *whose, "--secret", secret, "--ask", self.ask, "--by", self.by)
        container = Names(client).instance
        try:
            ran = self.server.execute(container, (COMMAND, *asked), "/", seconds, SAID_CAP)
        except VendorFailed as error:
            raise NothingShown(f"the instance couldn't be asked: {error}") from None
        if ran.exit_code != 0:
            why = FOR_GOOD.get(ran.exit_code, f"the instance's command exited {ran.exit_code}")
            raise NothingShown(why, for_good=ran.exit_code in FOR_GOOD)
        # Docker gives its errors in with its output, so the contract's line may not be the last.
        lines = ran.output.decode(errors="replace").splitlines()
        shown = next(filter(None, map(shown_from, reversed(lines))), None)
        if shown is None:
            why = "what the instance's command printed isn't of the contract"
            raise NothingShown(why, for_good=True)
        if (shown.client, shown.secret) != (client, secret) or work not in ("", shown.work):
            raise NothingShown("the instance showed another rotation", for_good=True)
        if sorted(shown.rotates) != sorted(ROTATED):
            why = "the instance's list of the secrets it rotates isn't this repository's"
            raise NothingShown(f"{why}: run this from the instance's release", for_good=True)
        return shown


def main(
    argv: Sequence[str],
    server: Server | None = None,
    user: Callable[[], int] = os.geteuid,
    lock: Path = LOCK,
    root: Path = Path("/"),
    limit: float = LIMIT,
    now: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    parser = argparse.ArgumentParser(
        prog="rotate_every_client.py", description="Rotate every client's secrets."
    )
    parser.add_argument("--by", required=True, help="the name of the Warden running it")
    parser.add_argument("--ask", help="go on with the run whose lines gave this name")
    given = parser.parse_args(argv)
    if user() != 0:
        return _ended(Answer.COULDNT_CHECK, "run it as root")
    if not given.by.strip():
        return _ended(Answer.FAILED, "--by has to name the Warden running it")
    at = clock()
    ask = name_of(at) if given.ask is None else given.ask
    asked = asked_at(ask)
    if asked is None or asked > at:
        return _ended(Answer.FAILED, "--ask isn't a name that a run of this gave")
    run = Run(server or Server(DOCKER_SOCKET), root, ask, given.by, limit, now, sleep)
    try:
        with held(lock):
            return _whole(run)
    except Busy:
        # Not swallowed: said, and nothing was asked.
        return _ended(Answer.COULDNT_CHECK, "another run of this is going, so this one gave way")
    except OSError as error:
        # Not swallowed: said by its type.
        reason = f"a file couldn't be used: {type(error).__name__}"
        return _ended(Answer.COULDNT_CHECK, reason, ask=ask)


def _whole(run: Run) -> int:
    clients = list(places(run.root))
    if not clients:
        return _ended(Answer.COULDNT_CHECK, "the kit has put no client on this server")
    done = run.every_client(clients)
    named = {
        "ask": run.ask,
        "not_reached": [each.client for each in done if each.outcome is Outcome.NOT_REACHED],
        "only_the_warden_rotates": list(WARDENS_SECRETS),
        "only_the_client_rotates": list(CLIENTS_SECRETS),
    }
    at = next((i for i, each in enumerate(done) if each.outcome is not Outcome.ROTATED), None)
    if at is None:
        return _ended(Answer.PASSED, **named)
    last = done[at].stands_by
    if last.outcome is Outcome.NOT_REACHED:
        # Every client before it is rotated, so only the stop of the one before holds it back.
        answer = Answer.COULDNT_CHECK
        reason = f"it stopped after {done[at - 1].client}: {Stands.STOPPED.value}"
    else:
        answer = Answer(last.outcome.value)
        reason = f"it stopped at {done[at].client}'s {last.secret}: {last.reason}"
    person = (
        "mend that, and then run this again with --ask and this ask's name to go on; after a"
        " rotation that was closed, or that finished without a new value, run it with no --ask"
    )
    return _ended(answer, reason, person=person, **named)


def _ended(answer: Answer, reason: str = "", **fields: object) -> int:
    _say(**fields, answer=answer.value, reason=reason)
    return EXIT_CODES[answer]


def _say(**fields: object) -> None:
    say(run="rotate every client", **fields)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
