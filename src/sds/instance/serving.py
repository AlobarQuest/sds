"""The instance's web application, built from the same wiring the runner uses, and served beside the
runner in one process.

`instance_application` builds the web application (`sds.instance.web.application`) from the wiring
and the outside parts: health reads the record's database as the running part, the paths read and
add to the record the runner adds to, and they check Change Manager's credential, the one object
`Wired` holds, and the login tokens with the checkers the settings give, whose published keys are
read through the instance's outbound guard. A server error's alert goes to alert-hub through the
instance's own sender, and one that isn't taken is tried again by the runner. Health shows whether
the runner's alerts arrive, what's known of the runner, and whether the heartbeat is set up.

`together` runs the server on a thread and, once it's listening, the runner's loop on the calling
thread until `ending` is set, which SIGTERM does, and gives 0 once both have stopped. The server is
told to stop as soon as `ending` is set, since the runner may wait for its work under way. Uvicorn
listens for no signal off the main thread, so the process's own SIGTERM handler is the one that ends
it. When either stops without being asked, or the server can't start, the other is stopped too, or
never started, and it gives `STOPPED_ALONE`, so the process exits non-zero and the hosting restarts
it. Every log line is one JSON object on stdout (Code Brain 3), the server's own too; there's no
access log and no server header, as in Change Manager. A request still running when the server is
told to stop gets `GRACEFUL_SHUTDOWN` seconds, then is cut off.
"""

import threading
from collections.abc import Callable
from datetime import datetime
from typing import Final

import structlog
import uvicorn
from fastapi import FastAPI

from sds.identity_and_secrets.heartbeat import Heartbeat
from sds.identity_and_secrets.login_settings import (
    login_token_checker,
    wardens_login_token_checker,
)
from sds.identity_and_secrets.private_hosts import Private
from sds.instance.alert_book import SentOrOwed
from sds.instance.alert_keys import ServerErrorAlerts
from sds.instance.json_logs import server_log_config
from sds.instance.settings import Settings
from sds.instance.web.application import web_application
from sds.instance.wiring import Outside, Wired
from sds.propose.draft_tries import DRAFT_TRIES

LOG = structlog.get_logger(__name__)

PORT: Final = Private.INSTANCE.port
STOPPED_ALONE: Final = 1
# The seconds a request may take to finish once the server is told to stop; then it's cut off, so
# the server always stops.
GRACEFUL_SHUTDOWN: Final = 10
# How often, in seconds, the start looks whether the server is listening yet.
LISTENING_POLL: Final = 0.05


def instance_application(
    settings: Settings,
    wired: Wired,
    outside: Outside,
    heartbeat: Heartbeat,
    commit: str,
    *,
    clock: Callable[[], datetime],
) -> FastAPI:
    """The web application for the build `commit`, from the wiring the runner uses. A login
    setting the checkers refuse raises, naming it."""
    return web_application(
        commit,
        outside.engine,
        SentOrOwed(outside.sender, wired.sender),
        ServerErrorAlerts(wired.instance),
        checker=login_token_checker(settings, outside.outbound),
        wardens_checker=wardens_login_token_checker(settings, outside.outbound),
        credential=wired.credential,
        record=outside.record,
        members=outside.members,
        onboardings=outside.onboardings,
        clock=clock,
        limits=wired.orchestrator.limits,
        draft_tries=settings.value_of(DRAFT_TRIES),
        alerts=wired.health.alerts,
        runner=wired.health.look,
        heartbeat=heartbeat.set_up,
    )


def server_config(application: FastAPI, instance: str) -> uvicorn.Config:
    """Uvicorn's configuration, which also sets its logging to JSON lines on stdout, each naming
    `instance`."""
    return uvicorn.Config(
        application,
        host="0.0.0.0",
        port=PORT,
        log_config=server_log_config(instance),
        access_log=False,
        server_header=False,
        timeout_graceful_shutdown=GRACEFUL_SHUTDOWN,
    )


def together(
    run: Callable[[threading.Event], None], server: uvicorn.Server, ending: threading.Event
) -> int:
    """Serves on a thread and runs `run`, the runner's loop, here, until `ending` is set or either
    stops. 0 when `ending` was set first; otherwise `STOPPED_ALONE`."""
    server_stopped = threading.Event()
    stopped_alone = threading.Event()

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
            if not server.should_exit or not ending.is_set():
                stopped_alone.set()
            server_stopped.set()
            ending.set()

    def stop_the_server() -> None:
        ending.wait()
        server.should_exit = True

    threading.Thread(target=stop_the_server, name="server's end", daemon=True).start()
    serving = threading.Thread(target=serve, name="server")
    serving.start()
    runner_raised = False
    try:
        if _listening(server, server_stopped, ending):
            run(ending)
    except Exception as error:
        # Not swallowed: logged by the error's type alone, since its text can hold what a part was
        # given, and the process exits non-zero below.
        LOG.error("the runner stopped", error=type(error).__name__)
        runner_raised = True
    finally:
        asked = ending.is_set() and not stopped_alone.is_set()
        ending.set()
        server.should_exit = True
        serving.join()
    if runner_raised or not asked:
        LOG.error("the instance stopped: the runner and the server stop together")
        return STOPPED_ALONE
    return 0


def _listening(server: uvicorn.Server, stopped: threading.Event, ending: threading.Event) -> bool:
    """Waits until the server is listening, so the runner never acts in a process whose server
    couldn't start; False when the server stopped or `ending` was set first."""
    while not server.started:
        if stopped.is_set() or ending.wait(LISTENING_POLL):
            return False
    return True
