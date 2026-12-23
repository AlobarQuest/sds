"""`main`, the console script `sds-instance`.

It reads the build's commit from where the image writes it (`sds.instance.build_commit`), and
refuses to start without one. It reads the settings file `--settings` names and refuses to start on
a bad one, naming it, with exit code 2 (rule 20); a part that refuses a value as it's built is
refused the same way, named by its setting or by the error's type. It reads Change Manager's
credential through the secret store once, keeping only its fingerprint, and refuses to start,
naming the secret, when it can't be read. Each refusal is one log line and exit code 2.

Otherwise it builds the outside parts (`sds.instance.outside`) on the placed Bitwarden token, the
placed landlord credential, and the Warden's stop file (`sds.instance.places`), wires the instance
with the credential, and builds the web application from that wiring (`sds.instance.serving`). It
serves the application with uvicorn beside the runner's loop (`sds.instance.runner`) until SIGTERM,
then exits 0; if either stops alone, both stop and it exits non-zero.
"""

import argparse
import signal
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import structlog
import uvicorn
from fastapi import FastAPI

from sds.identity_and_secrets.https_sender import HttpsSender, no_redirect_opener
from sds.identity_and_secrets.outbound import Outbound, Sender
from sds.instance.build_commit import COMMIT_FILE, read_commit
from sds.instance.instance_secrets import (
    CredentialUnreadError,
    change_managers_credential,
    client_of,
    sdk_for,
    store_for,
)
from sds.instance.json_logs import configure_logging
from sds.instance.outside import outside_parts
from sds.instance.outside_settings import the_landlords_host
from sds.instance.places import (
    BITWARDEN_TOKEN_FILE,
    LANDLORD_CREDENTIAL_FILE,
    WARDENS_STOP_FILE,
)
from sds.instance.runner import Runner
from sds.instance.serving import instance_application, server_config, together
from sds.instance.settings import Settings, SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wiring import Wired, wire
from sds.modules.bitwarden.sdk import Sdk

LOG = structlog.get_logger(__name__)

REFUSES_TO_START: Final = 2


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


def until_sigterm() -> threading.Event:
    """An event that SIGTERM sets. Only the main thread can call this."""
    ending = threading.Event()
    signal.signal(signal.SIGTERM, lambda number, frame: ending.set())
    return ending


def main(
    argv: Sequence[str] | None = None,
    *,
    start: Start = Start(),
    serve: Callable[[Wired, FastAPI], int] | None = None,
) -> int:
    """`serve` runs the runner and the server and gives the exit code; only a test gives another."""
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
        wired, application = _parts(settings, commit, start)
    except SettingsRefusedError as refusal:
        LOG.error("the instance refuses to start on its settings", problems=list(refusal.problems))
        return REFUSES_TO_START
    except CredentialUnreadError as unread:
        LOG.error(
            "the instance refuses to start without a secret", secret=unread.secret, why=unread.why
        )
        return REFUSES_TO_START
    except Exception as error:
        # Not swallowed: the start is refused, logged by the error's type alone, since its text
        # can hold what a part was given.
        LOG.error("the instance couldn't build its parts", error=type(error).__name__)
        return REFUSES_TO_START
    LOG.info("the instance started", commit=commit)
    return (serve or _serve)(wired, application)


def _parts(settings: Settings, commit: str, start: Start) -> tuple[Wired, FastAPI]:
    outbound = Outbound(
        start.sender or HttpsSender(no_redirect_opener()),
        sleep=time.sleep,
        private=the_landlords_host(settings),
    )
    sdk = start.sdk or sdk_for(settings)
    outside = outside_parts(
        settings,
        token_file=start.token_file,
        sdk=sdk,
        outbound=outbound,
        stop_file=start.stop_file,
        landlord_credential_file=start.landlord_credential_file,
    )
    store = store_for(settings, start.token_file, sdk)
    credential = change_managers_credential(store, client_of(settings))
    wired = wire(settings, outside, clock=_now, credential=credential)
    return wired, instance_application(settings, wired, outside, commit, clock=_now)


def _serve(wired: Wired, application: FastAPI) -> int:
    ending = until_sigterm()
    server = uvicorn.Server(server_config(application))
    return together(Runner(wired, _now).run, server, ending)
