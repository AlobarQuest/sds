"""The instance's web application, built from the same wiring the runner uses, and served beside the
runner in one process.

`instance_application` builds the web application (`sds.instance.web.application`) from the wiring
and the outside parts: health reads the record's database as the running part, the paths read and
add to the record the runner adds to, and they check Change Manager's credential, the one object
`Wired` holds, and the login tokens with the checkers the settings give, whose published keys are
read through the instance's outbound guard. A server error's alert goes to alert-hub through the
instance's own sender.

`together` runs the server on a thread and the runner's loop on the calling thread until `ending`
is set, which SIGTERM does, then stops both and gives 0. Uvicorn listens for no signal off the main
thread, so the process's own SIGTERM handler is the one that ends it. When either stops without
being asked, the other is stopped too and it gives `STOPPED_ALONE`, so the process exits non-zero
and the hosting restarts it. Every log line is one JSON object on stdout (Code Brain 3), the
server's own too; there's no access log and no server header, as in Change Manager.
"""

import threading
from collections.abc import Callable
from datetime import datetime
from typing import Final

import structlog
import uvicorn
from fastapi import FastAPI

from sds.identity_and_secrets.login_settings import (
    login_token_checker,
    wardens_login_token_checker,
)
from sds.instance.alert_keys import ServerErrorAlerts
from sds.instance.json_logs import server_log_config
from sds.instance.settings import Settings
from sds.instance.web.application import web_application
from sds.instance.wiring import Outside, Wired

LOG = structlog.get_logger(__name__)

PORT: Final = 8000
STOPPED_ALONE: Final = 1


def instance_application(
    settings: Settings,
    wired: Wired,
    outside: Outside,
    commit: str,
    *,
    clock: Callable[[], datetime],
) -> FastAPI:
    """The web application for the build `commit`, from the wiring the runner uses. A login
    setting the checkers refuse raises, naming it."""
    return web_application(
        commit,
        outside.engine,
        wired.sender,
        ServerErrorAlerts(wired.instance),
        checker=login_token_checker(settings, outside.outbound),
        wardens_checker=wardens_login_token_checker(settings, outside.outbound),
        credential=wired.credential,
        record=outside.record,
        members=outside.members,
        clock=clock,
        limits=wired.orchestrator.limits,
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


def together(
    run: Callable[[threading.Event], None], server: uvicorn.Server, ending: threading.Event
) -> int:
    """Serves on a thread and runs `run`, the runner's loop, here, until `ending` is set or either
    stops. 0 when `ending` was set first; otherwise `STOPPED_ALONE`."""
    server_stopped = threading.Event()

    def serve() -> None:
        try:
            server.run()
        except SystemExit as stopped:
            # Not swallowed: uvicorn exits this way when it can't start, such as on a port that's
            # taken; logged, and the process exits non-zero below.
            LOG.error("the server couldn't start", code=stopped.code)
        except Exception as error:
            # Not swallowed: logged by the error's type alone, since its text can hold what a part
            # was given, and the process exits non-zero below.
            LOG.error("the server stopped", error=type(error).__name__)
        finally:
            server_stopped.set()
            ending.set()

    serving = threading.Thread(target=serve, name="server")
    serving.start()
    runner_raised = False
    try:
        run(ending)
    except Exception as error:
        # Not swallowed: logged by the error's type alone, since its text can hold what a part was
        # given, and the process exits non-zero below.
        LOG.error("the runner stopped", error=type(error).__name__)
        runner_raised = True
    finally:
        asked = ending.is_set() and not server_stopped.is_set()
        server.should_exit = True
        serving.join()
    if runner_raised or not asked:
        LOG.error("the instance stopped: the runner and the server stop together")
        return STOPPED_ALONE
    return 0
