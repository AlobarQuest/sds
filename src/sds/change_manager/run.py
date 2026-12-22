"""Change Manager's entry point, the console script `sds-change-manager`.

It reads the build's commit from where the image writes it (`sds.instance.build_commit`), and
refuses to start without one. It reads the settings file `--settings` names, and refuses to start
on a bad one, naming it (rule 20); a part that refuses a setting as it's built is refused the same
way, and so is an instance address with a path, since the caller takes the instance's host alone.
Any other error building a part refuses too, named by its type alone. A refusal is one log line and
exit code 2.

Otherwise it builds the parts: the outbound guard over the HTTPS sender; the sign-in's parts, the
pending sign-ins, each way's with a key made as it's built, and the sessions in memory, the client's
and the Warden's apart; and the caller,
with Change Manager's credential read where the landlord places it (D-168). It serves the
application with uvicorn on `PORT` until SIGTERM, which uvicorn handles. Every log line is one JSON
object on stdout (Code Brain 3), the server's own lines too; there's no access log, since a
request's query can hold a sign-in's code.
"""

import argparse
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

import structlog
import uvicorn
from fastapi import FastAPI

from sds.change_manager.application import change_manager_application
from sds.change_manager.caller import Caller
from sds.change_manager.pending_sign_ins import PendingSignIns
from sds.change_manager.places import CREDENTIAL_FILE
from sds.change_manager.sessions import Sessions
from sds.change_manager.settings import INSTANCE_ADDRESS, read_change_managers_settings
from sds.change_manager.sign_in_parts import sign_in_parts, wardens_sign_in_parts
from sds.change_manager.wardens_view import WardensSignIn
from sds.identity_and_secrets.https_sender import HttpsSender, no_redirect_opener
from sds.identity_and_secrets.outbound import Outbound, Sender
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.instance.build_commit import COMMIT_FILE, read_commit
from sds.instance.json_logs import configure_logging, server_log_config
from sds.instance.kinds import host_and_path
from sds.instance.settings import Settings, SettingsRefusedError

LOG = structlog.get_logger(__name__)

PORT: Final = 8000
REFUSES_TO_START: Final = 2
NOT_A_HOST_ALONE: Final = "it has a path, and Change Manager calls its instance's host alone"


def main(
    argv: Sequence[str] | None = None,
    *,
    commit_file: Path = COMMIT_FILE,
    credential_file: Path = CREDENTIAL_FILE,
    sender: Sender | None = None,
    serve: Callable[[FastAPI], object] | None = None,
) -> int:
    """`commit_file` and `credential_file` are where the image and the landlord place the build's
    commit and Change Manager's credential, and `sender` is the HTTPS sender under the outbound
    guard; each is given in place of the production one only by a test."""
    parser = argparse.ArgumentParser(
        prog="sds-change-manager", description="Run a client's Change Manager."
    )
    parser.add_argument("--settings", type=Path, required=True, help="the configuration file")
    arguments = parser.parse_args(argv)
    configure_logging()
    commit = read_commit(commit_file)
    if commit is None:
        LOG.error("Change Manager's build has no commit")
        return REFUSES_TO_START
    try:
        settings = read_change_managers_settings(arguments.settings)
        outbound = Outbound(sender or HttpsSender(no_redirect_opener()), sleep=time.sleep)
        application = _application(settings, commit, outbound, PlacedFile(credential_file))
    except SettingsRefusedError as refusal:
        LOG.error(
            "Change Manager refuses to start on its settings", problems=list(refusal.problems)
        )
        return REFUSES_TO_START
    except Exception as error:
        # Not swallowed: the start is refused, logged by the error's type alone, since its text
        # can hold what a part was given.
        LOG.error("Change Manager couldn't build its parts", error=type(error).__name__)
        return REFUSES_TO_START
    LOG.info("Change Manager is starting", commit=commit)
    (serve or _serve)(application)
    return 0


def _application(
    settings: Settings, commit: str, outbound: Outbound, credential: PlacedFile
) -> FastAPI:
    host, path = host_and_path(settings.value_of(INSTANCE_ADDRESS))
    if path not in ("", "/"):
        raise SettingsRefusedError((f"{INSTANCE_ADDRESS.name}: {NOT_A_HOST_ALONE}",))
    return change_manager_application(
        commit,
        sign_in_parts=sign_in_parts(settings, outbound),
        pending=PendingSignIns(time.monotonic),
        sessions=Sessions(time.time),
        caller=Caller(host, outbound, credential),
        wardens=WardensSignIn(
            wardens_sign_in_parts(settings, outbound),
            PendingSignIns(time.monotonic),
            Sessions(time.time),
        ),
    )


def server_config(application: FastAPI) -> uvicorn.Config:
    """Uvicorn's configuration, which also sets its logging to JSON lines on stdout."""
    return uvicorn.Config(
        application,
        host="0.0.0.0",
        port=PORT,
        log_config=server_log_config(),
        access_log=False,
        server_header=False,
    )


def _serve(application: FastAPI) -> None:
    uvicorn.Server(server_config(application)).run()
