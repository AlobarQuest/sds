"""Lists what taking over an existing app would take, and proves that a backup of each of its
databases restores. It changes nothing in the app: SDS doesn't move one yet. A person runs it inside
the landlord's own container, as its user (`docs/operations/take-over.md`):

    python -m sds.landlord.take_over --client <name> --app <uuid> [--database <uuid>]...

It isn't an ask and has no address, so no instance can start one.

1. It takes the one lock there is, so two never run at once, and removes a throwaway container that
   a killed run left.
2. It refuses what SDS doesn't take over (`take_over_refusals`), before it backs anything up.
3. It writes out the list and its fingerprint (`take_over_list`).
4. It proves a backup of each database (`backup_proof`).
5. It keeps the list, its fingerprint, and the proofs in the landlord's state (`journal`).

Its last log line gives the answer: passed, exit 0, when all of the list was read and each backup
restored whole; failed, exit 1, when it's refused or a backup isn't good; or couldn't check, exit 3,
for anything that couldn't be read or run, an interruption among them. Run again, it lists and
proves again, and what's kept is the new one (rule 21). No line holds a setting's value, a
credential, or a tool's own text (rule 23).
"""

import argparse
import fcntl
import os
import signal
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Final, NoReturn

from sds.checks.result import Answer, Result, combine
from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.landlord.__main__ import landlord_from
from sds.landlord.asks import Landlord
from sds.landlord.backup_proof import Proof, Prover, remove_left
from sds.landlord.backups import NO_BACKUPS
from sds.landlord.clients import ListError
from sds.landlord.docker_proof import ProofDocker, ProvingDocker
from sds.landlord.journal import JournalError
from sds.landlord.logs import log
from sds.landlord.settings import SettingError, settings_from
from sds.landlord.state_files import TAKE_OVER_LOCK
from sds.landlord.take_over_list import TakeOverList, take_over_list
from sds.landlord.take_over_refusals import (
    Asked,
    TakeOverRefused,
    check_list,
    standing_here,
)
from sds.landlord.vendors import VendorFailed

CHECK: Final = "the takeover's list and backups"
EXIT_CODES: Final = {Answer.PASSED: 0, Answer.FAILED: 1, Answer.COULDNT_CHECK: 3}


class _CouldntCheck(Exception):
    """The command can't go on. The message says why, and gives no value."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _CouldntCheck(message)


def main(arguments: Sequence[str], environment: Mapping[str, str]) -> int:
    try:
        with _ended_by_signals():
            asked = _asked(arguments)
            settings = settings_from(environment)
            docker = ProvingDocker(str(settings.docker_socket))
            landlord = landlord_from(settings, https_sender(), docker)
            result = take_over(landlord, docker, settings.state, settings.disk_free_mib, asked)
    except (_CouldntCheck, SettingError) as error:
        # Not swallowed: said as couldn't check. A setting's error names settings, and no value.
        result = Result(CHECK, Answer.COULDNT_CHECK, str(error))
    except KeyboardInterrupt:
        # Not swallowed: what the run made is removed by now, and the answer says it was stopped.
        result = Result(CHECK, Answer.COULDNT_CHECK, "it was interrupted")
    log(
        "takeover check ended",
        answer=result.answer.value,
        reason=result.reason,
        examined=result.examined,
    )
    return EXIT_CODES[result.answer]


@contextmanager
def _ended_by_signals() -> Iterator[None]:
    """Takes a request to end as Ctrl-C, so that a throwaway container is removed first."""

    def interrupt(number: int, frame: object) -> NoReturn:
        raise KeyboardInterrupt

    before = {each: signal.signal(each, interrupt) for each in (signal.SIGTERM, signal.SIGHUP)}
    try:
        yield
    finally:
        for each, handler in before.items():
            signal.signal(each, handler)


def _asked(arguments: Sequence[str]) -> Asked:
    parser = _Parser(
        prog="python -m sds.landlord.take_over",
        description="List what a takeover would take, and prove its databases' backups",
    )
    parser.add_argument("--client", required=True, help="the client that would get the app")
    parser.add_argument("--app", required=True, help="the application's uuid in Coolify")
    parser.add_argument(
        "--database", action="append", default=[], help="the uuid of one of its databases"
    )
    given = parser.parse_args(arguments)
    resources = [given.app, *given.database]
    if not all(is_a_name(each) for each in (given.client, *resources)):
        raise _CouldntCheck("the client, the app, or a database isn't a lowercase name")
    if len(set(resources)) != len(resources):
        raise _CouldntCheck("the app or a database is given twice")
    return Asked(given.client, given.app, tuple(given.database))


def take_over(
    landlord: Landlord, docker: ProofDocker, state: Path, kept_free_mib: int, asked: Asked
) -> Result:
    """Lists what `asked` names, proves its backups, and keeps both."""
    try:
        with _alone(state):
            remove_left(docker)
            version = landlord.coolifys_version.look()
            if version.answer is not Answer.PASSED:
                raise _CouldntCheck(version.reason)
            return _listed_and_proven(landlord, docker, kept_free_mib, asked)
    except TakeOverRefused as error:
        # Not swallowed: refused, with its reason.
        return Result(CHECK, Answer.FAILED, f"refused, and nothing is backed up: {error}")
    except (_CouldntCheck, ListError, JournalError, VendorFailed) as error:
        # Not swallowed: couldn't check, with its reason, which holds no secret.
        return Result(CHECK, Answer.COULDNT_CHECK, str(error))


@contextmanager
def _alone(state: Path) -> Iterator[None]:
    """Holds the takeover's lock, which another run of this command would hold."""
    try:
        lock = (state / TAKE_OVER_LOCK).open("a")
    except OSError as error:
        raise _CouldntCheck(f"the lock can't be opened: {type(error).__name__}") from None
    with lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise _CouldntCheck("another one is running; run it again once that ends") from None
        yield


def _listed_and_proven(
    landlord: Landlord, docker: ProofDocker, kept_free_mib: int, asked: Asked
) -> Result:
    if asked.databases and landlord.backups is None:
        raise _CouldntCheck(NO_BACKUPS)
    check_list(landlord, asked)
    listed = take_over_list(landlord, docker, asked, standing_here(landlord, docker, asked))
    log("what a takeover would take", list=listed.content, fingerprint=listed.fingerprint)
    proofs = []
    if landlord.backups is not None:
        prover = Prover(landlord, landlord.backups, docker, kept_free_mib)
        for uuid, source in listed.sources.items():
            proofs.append(_unread(uuid) if source is None else prover.prove(asked.client, source))
            log("a database's backup is judged", **proofs[-1].as_kept())
    result = _answered(listed, proofs)
    _keep(landlord, asked, listed, proofs, result)
    return result


def _unread(uuid: str) -> Proof:
    reason = "the database couldn't be read, so it isn't backed up"
    return Proof(uuid, Result(f"the backup of {uuid}", Answer.COULDNT_CHECK, reason))


def _answered(listed: TakeOverList, proofs: Sequence[Proof]) -> Result:
    """The one answer, with every reason there is for it."""
    results = [Result("the list", Answer.COULDNT_CHECK, each) for each in listed.unread]
    results += [each.result for each in proofs]
    if not results:
        return Result(CHECK, Answer.PASSED, examined="the list; no database was given")
    answer = combine(CHECK, results).answer
    if answer is Answer.PASSED:
        return Result(CHECK, answer, examined=f"the list, and {len(proofs)} databases' backups")
    reasons = [f"{e.check}: {e.reason}" for e in results if e.answer is not Answer.PASSED]
    return Result(CHECK, answer, "; ".join(reasons))


def _keep(
    landlord: Landlord,
    asked: Asked,
    listed: TakeOverList,
    proofs: Sequence[Proof],
    result: Result,
) -> None:
    record = {
        "client": asked.client,
        "app": asked.app,
        "time": landlord.launches.now().isoformat(),
        "answer": result.answer.value,
        "reason": result.reason,
        "list": listed.content,
        "fingerprint": listed.fingerprint,
        "proofs": [each.as_kept() for each in proofs],
    }
    landlord.launches.journal.write_take_over(asked.client, asked.app, record)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
