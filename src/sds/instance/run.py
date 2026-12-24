"""`main`, the console script `sds-instance`.

It reads the build's commit from where the image writes it (`sds.instance.build_commit`), and
refuses to start without one. It reads the settings file `--settings` names and refuses to start on
a bad one, naming it, with exit code 2 (rule 20); a part that refuses a value as it's built is
refused the same way, named by its setting or by the error's type. It refuses to start on a record
that isn't migrated to what its code needs, and starts on one a release ahead
(`sds.instance.record_ready`), and on a setting that names a member that record doesn't know
(`sds.instance.members_named`). It lists Change Manager's credential, keeping only fingerprints: the
secret's value, or both values of a rotation of it that the record says hasn't ended
(`sds.identity_and_secrets.rotation_listing`), and refuses to start, naming the secret, when it
isn't there. Each refusal is one log line and exit code 2, but for a record or a secret it can't
read, which is couldn't check, exit code 3: Docker starts it again, so it goes on once that answers.

Otherwise it builds the outside parts (`sds.instance.outside`) on the placed Bitwarden token, the
placed landlord credential, and the Warden's stop file (`sds.instance.places`), wires the instance
with the credential, and builds the web application from that wiring (`sds.instance.serving`). It
serves the application with uvicorn beside the runner until SIGTERM, then exits 0; if either stops
alone, both stop and it exits non-zero. Beside them it sends the heartbeat
(`sds.instance.heartbeat`), whether or not this process is the record's runner; with no address
placed, the instance starts all the same. Once the settings are read, every log line names the
instance. Only one runner acts on a record (`sds.instance.one_runner`), so the runner's outside
parts each act only while this process holds the record's lock (`sds.instance.acting`); the web
application's don't ask, and it answers either way.
"""

import argparse
import signal
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import structlog
import uvicorn
from fastapi import FastAPI
from sqlalchemy import Engine

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.https_sender import HttpsSender, no_redirect_opener
from sds.identity_and_secrets.outbound import Outbound, Sender
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.rotation_listing import CredentialUnreadError
from sds.instance.acting import (
    Acting,
    RunnersMemberRecord,
    RunnersModel,
    RunnersRecord,
    runners_sdk,
    runners_sender,
)
from sds.instance.build_commit import COMMIT_FILE, read_commit
from sds.instance.heartbeat import Beats, instances_heartbeat
from sds.instance.heartbeat_settings import HEARTBEAT_EVERY
from sds.instance.instance_secrets import (
    change_managers_credential,
    client_of,
    sdk_for,
    store_for,
    temporaries_for,
)
from sds.instance.json_logs import configure_logging
from sds.instance.members_named import check_the_members_named, names_a_member
from sds.instance.one_runner import OneRunner
from sds.instance.outside import outside_parts
from sds.instance.outside_settings import the_landlords_host
from sds.instance.places import (
    BITWARDEN_TOKEN_FILE,
    HEARTBEAT_ADDRESS_FILE,
    LANDLORD_CREDENTIAL_FILE,
    WARDENS_STOP_FILE,
)
from sds.instance.record_ready import record_is_ready
from sds.instance.run_settings import INSTANCE_NAME
from sds.instance.serving import instance_application, server_config, together
from sds.instance.settings import Settings, SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wiring import Outside, wire
from sds.modules.bitwarden.sdk import Sdk
from sds.record.postgres_record import PostgresMemberList
from sds.record.runner_lock import RunnerLock

LOG = structlog.get_logger(__name__)

REFUSES_TO_START: Final = 2
COULDNT_CHECK: Final = 3


class RecordNotReadyError(Exception):
    """The record isn't one the instance can start on, or that couldn't be checked."""

    def __init__(self, found: Result) -> None:
        super().__init__(found.reason)
        self.found = found


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Start:
    """What the start reads from outside the code: where the image writes the build's commit,
    where the landlord places each file, the Bitwarden SDK, and the HTTPS sender under the outbound
    guard; for each of the last two, None is the real one. Each is given in place of the production
    one only by a test."""

    commit_file: Path = COMMIT_FILE
    token_file: Path = BITWARDEN_TOKEN_FILE
    sdk: Callable[[str, str], Sdk] | None = None
    sender: Sender | None = None
    stop_file: Path = WARDENS_STOP_FILE
    landlord_credential_file: Path = LANDLORD_CREDENTIAL_FILE
    heartbeat_file: Path = HEARTBEAT_ADDRESS_FILE


@dataclass(frozen=True)
class Parts:
    """What one process serves together."""

    runner: OneRunner
    application: FastAPI
    beats: Beats


def until_sigterm() -> threading.Event:
    """An event that SIGTERM sets. Only the main thread can call this."""
    ending = threading.Event()
    signal.signal(signal.SIGTERM, lambda number, frame: ending.set())
    return ending


def main(
    argv: Sequence[str] | None = None,
    *,
    start: Start = Start(),
    serve: Callable[[Parts], int] | None = None,
) -> int:
    """`serve` runs the parts and gives the exit code; only a test gives another."""
    parser = argparse.ArgumentParser(prog="sds-instance", description="Run one SDS instance.")
    parser.add_argument("--settings", type=Path, required=True, help="the configuration file")
    arguments = parser.parse_args(argv)
    configure_logging()
    commit = read_commit(start.commit_file)
    if commit is None:
        LOG.error("the instance's build has no commit")
        return REFUSES_TO_START
    try:
        settings = read_the_instances_settings(arguments.settings)
        configure_logging(settings.value_of(INSTANCE_NAME))
        parts = _parts(settings, commit, start)
    except SettingsRefusedError as refusal:
        LOG.error("the instance refuses to start on its settings", problems=list(refusal.problems))
        return REFUSES_TO_START
    except CredentialUnreadError as unread:
        return _refused_without_a_secret(unread)
    except RecordNotReadyError as refusal:
        return _refused_on_its_record(refusal.found)
    except Exception as error:
        # Not swallowed: the start is refused, logged by the error's type alone, since its text
        # can hold what a part was given.
        LOG.error("the instance couldn't build its parts", error=type(error).__name__)
        return REFUSES_TO_START
    LOG.info("the instance started", commit=commit)
    return (serve or _serve)(parts)


def _refused_without_a_secret(unread: CredentialUnreadError) -> int:
    if unread.answer is Answer.FAILED:
        LOG.error(
            "the instance refuses to start without a secret", secret=unread.secret, why=unread.why
        )
        return REFUSES_TO_START
    LOG.error(
        "the instance couldn't check a secret, so it doesn't start",
        secret=unread.secret,
        why=unread.why,
    )
    return COULDNT_CHECK


def _refused_on_its_record(found: Result) -> int:
    if found.answer is Answer.FAILED:
        LOG.error("the instance refuses to start on its record", why=found.reason)
        return REFUSES_TO_START
    LOG.error("the instance couldn't check its record, so it doesn't start", why=found.reason)
    return COULDNT_CHECK


def _parts(settings: Settings, commit: str, start: Start) -> Parts:
    """The runner, the web application, and the heartbeat. The runner shares the record's database
    with the others and nothing else that reaches outside: its parts are refused unless it holds
    the record's lock."""
    sender = start.sender or HttpsSender(no_redirect_opener())
    sdk = start.sdk or sdk_for(settings)
    outside = _outside(settings, start, sender, sdk)
    lock = RunnerLock(outside.engine)
    acting = Acting(lock)
    runners = _outside(
        settings,
        start,
        runners_sender(sender, acting),
        runners_sdk(sdk, acting),
        engine=outside.engine,
        in_memory=True,
    )
    runners = replace(
        runners,
        record=RunnersRecord(runners.record, acting, _now),
        member_record=RunnersMemberRecord(runners.member_record, acting, _now),
        model=RunnersModel(runners.model, acting),
    )
    ready = record_is_ready(outside.engine)
    if ready.answer is not Answer.PASSED:
        raise RecordNotReadyError(ready)
    _check_the_members_named(settings, outside.engine)
    # The process's own parts, not the runner's: it lists before it holds the record's lock.
    credential = change_managers_credential(
        outside.record,
        store_for(settings, start.token_file, sdk),
        temporaries_for(settings, start.token_file, sdk),
    )
    wired = wire(settings, runners, clock=_now, credential=credential)
    runner = OneRunner(
        wired, _now, lock=lock, acting=acting, engine=outside.engine, sender=outside.sender
    )
    heartbeat = instances_heartbeat(PlacedFile(start.heartbeat_file), outside.outbound)
    return Parts(
        runner,
        instance_application(settings, wired, outside, heartbeat, commit, clock=_now),
        Beats(heartbeat, lambda: wired.health.look().whole, settings.value_of(HEARTBEAT_EVERY)),
    )


def _check_the_members_named(settings: Settings, engine: Engine) -> None:
    if not names_a_member(settings):
        return
    try:
        known = PostgresMemberList(engine).members(client_of(settings).name)
    except Exception as error:
        # Not swallowed: couldn't check, named by the error's type, since its text can hold a row's.
        why = f"the record's members couldn't be read: {type(error).__name__}"
        unread = Result("the settings name members the record knows", Answer.COULDNT_CHECK, why)
        raise RecordNotReadyError(unread) from None
    check_the_members_named(settings, (member.name for member in known))


def _outside(
    settings: Settings,
    start: Start,
    sender: Sender,
    sdk: Callable[[str, str], Sdk],
    engine: Engine | None = None,
    in_memory: bool = False,
) -> Outside:
    return outside_parts(
        settings,
        token_file=start.token_file,
        sdk=sdk,
        outbound=Outbound(sender, sleep=time.sleep, private=the_landlords_host(settings)),
        stop_file=start.stop_file,
        landlord_credential_file=start.landlord_credential_file,
        engine=engine,
        in_memory=in_memory,
    )


def _serve(parts: Parts) -> int:
    ending = until_sigterm()
    server = uvicorn.Server(server_config(parts.application, parts.runner.wired.instance))
    parts.beats.start(ending)
    return together(parts.runner.run, server, ending)
