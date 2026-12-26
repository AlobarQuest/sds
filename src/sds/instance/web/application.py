"""The factory: the web application, built from its arguments alone.

It reads no environment variable and no setting, configures no logging, and starts nothing. The
instance's startup, which comes later, configures the log's output and serves what this builds.
FastAPI's docs and schema routes are off: nothing uses them. So is FastAPI's own telemetry, which
an environment variable (`FASTAPI_OTEL_AUTO_CONFIGURE`) could otherwise turn on: FastAPI still reads
that variable, and the value given here outranks it.

It mounts health and the instance's paths, all behind Change Manager's credential (HQ decision
D-131): the client's (`client_paths`), behind the client's login token, and the Warden's reads
(`wardens_read`) and acts (`wardens_paths`), behind the Warden's login token. Each login checker
goes to its own paths only. Every input is required: none has a default that would mount a path
unchecked.

The middleware, from the outside in: a fresh request id, the id bound into the log's context, the
server-error alarm, then FastAPI's handlers for a refused or invalid request.
"""

from collections.abc import Callable
from datetime import datetime

from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy import Engine
from starlette.exceptions import HTTPException

from sds.checks.result import Result
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.heartbeat import SetUp
from sds.instance.alarm import SendsAlerts
from sds.instance.runner_health import Look
from sds.instance.web.client_paths import ReadsAndAdds, client_paths
from sds.instance.web.errors import answer_http_error, answer_invalid_request
from sds.instance.web.every_application import TELEMETRY_OFF
from sds.instance.web.health import health_routes
from sds.instance.web.request_ids import HEADER, BindRequestId, refuse_every_given_id
from sds.instance.web.server_errors import ServerErrorAlarm, ServerErrorSetup
from sds.instance.web.wardens_paths import wardens_paths
from sds.instance.web.wardens_read import wardens_read
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.limits import TimeLimits
from sds.record.onboardings import Onboardings


def web_application(
    build: str | None,
    engine: Engine,
    sender: SendsAlerts,
    setup: ServerErrorSetup,
    *,
    checker: ChecksALogin,
    wardens_checker: ChecksALogin,
    credential: ChangeManagerCredential,
    record: ReadsAndAdds,
    members: Callable[[], object],
    onboardings: Onboardings,
    clock: Callable[[], datetime],
    limits: TimeLimits,
    draft_tries: int,
    alerts: Callable[[], Result],
    runner: Callable[[], Look],
    heartbeat: Callable[[], SetUp],
) -> FastAPI:
    """`build` names the build this process runs, or is None when it's unknown. `engine` opens the
    record's database as the running part. `sender` and `setup` send a server error's alert.

    The paths take the rest: `checker` checks the client's login token, `wardens_checker` the
    Warden's, `credential` is Change Manager's, `record` is the record the paths read and add to,
    `members` gives the client's members (a `Portfolio` or `Unread`), `onboardings` is the client's
    member record, which the paths read onboardings from and add the client's answers and changes
    and the Warden's switches to, `clock`
    gives the time, with a zone, `limits` are the stages' time limits, and `draft_tries` is how
    many tries a draft at Propose gets, which the Warden's paths read. Health shows the last three:
    `alerts` says whether alerts reach alert-hub, `runner` what's known of the runner, and
    `heartbeat` whether its address is placed."""
    application = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, telemetry=TELEMETRY_OFF)
    application.add_exception_handler(HTTPException, answer_http_error)
    application.add_exception_handler(RequestValidationError, answer_invalid_request)
    # Each added middleware wraps the ones added before it.
    application.add_middleware(ServerErrorAlarm, sender=sender, setup=setup)
    application.add_middleware(BindRequestId)
    application.add_middleware(
        CorrelationIdMiddleware, header_name=HEADER, validator=refuse_every_given_id
    )
    application.include_router(health_routes(build, engine, alerts, runner, heartbeat))
    application.include_router(
        client_paths(checker, credential, record, members, onboardings, clock)
    )
    application.include_router(
        wardens_read(
            wardens_checker,
            credential,
            record,
            members,
            onboardings,
            clock,
            limits=limits,
            draft_tries=draft_tries,
        )
    )
    application.include_router(
        wardens_paths(
            wardens_checker,
            credential,
            record,
            onboardings,
            clock,
            limits=limits,
            draft_tries=draft_tries,
        )
    )
    return application
