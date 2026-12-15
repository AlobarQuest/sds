"""`main`, the console script `sds-instance`: it reads the settings file `--settings` names and
refuses to start on a bad one, naming it, with exit code 2 (rule 20); a part that refuses a value
as it's built is refused the same way, named by the error's type. Otherwise it builds the
outside parts (`sds.instance.outside`) on the placed Bitwarden token, the placed landlord
credential, and the Warden's stop file (`sds.instance.places`), wires the instance, and runs the
runner's loop (`sds.instance.runner`) until SIGTERM, then exits 0.
"""

import argparse
import signal
import threading
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import structlog

from sds.identity_and_secrets.https_sender import HttpsSender, no_redirect_opener
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.json_logs import configure_logging
from sds.instance.outside import outside_parts
from sds.instance.places import (
    BITWARDEN_TOKEN_FILE,
    LANDLORD_CREDENTIAL_FILE,
    WARDENS_STOP_FILE,
)
from sds.instance.runner import Runner
from sds.instance.settings import SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wiring import wire
from sds.modules.bitwarden.sdk import real_sdk

LOG = structlog.get_logger(__name__)

REFUSES_TO_START: Final = 2


def _now() -> datetime:
    return datetime.now(UTC)


def until_sigterm() -> threading.Event:
    """An event that SIGTERM sets. Only the main thread can call this."""
    ending = threading.Event()
    signal.signal(signal.SIGTERM, lambda number, frame: ending.set())
    return ending


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sds-instance", description="Run one SDS instance.")
    parser.add_argument("--settings", type=Path, required=True, help="the configuration file")
    arguments = parser.parse_args(argv)
    configure_logging()
    clock = _now
    try:
        settings = read_the_instances_settings(arguments.settings)
    except SettingsRefusedError as refusal:
        LOG.error("the instance refuses to start on its settings", problems=list(refusal.problems))
        return REFUSES_TO_START
    try:
        outside = outside_parts(
            settings,
            token_file=BITWARDEN_TOKEN_FILE,
            sdk=real_sdk,
            outbound=Outbound(HttpsSender(no_redirect_opener()), sleep=time.sleep),
            stop_file=WARDENS_STOP_FILE,
            landlord_credential_file=LANDLORD_CREDENTIAL_FILE,
        )
        wired = wire(settings, outside, clock=clock)
    except Exception as error:
        # Not swallowed: the start is refused, logged by the error's type alone, since its text
        # can hold what a part was given.
        LOG.error("the instance couldn't build its parts", error=type(error).__name__)
        return REFUSES_TO_START
    LOG.info("the instance started")
    Runner(wired, clock).run(until_sigterm())
    return 0
