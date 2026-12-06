"""Change Manager's web application, built from its arguments alone.

It reads no environment variable and no setting, configures no logging, starts no server, and
listens on nothing: Change Manager's entry point does those. FastAPI's docs and schema routes are
off, and so is its telemetry, as in the instance's application.

It mounts `/health/live` alone. There's no `/health/ready`: Change Manager has no database, and what
ready would mean for it isn't settled. An exception nothing else answers gets the server error's
answer, a 500 in the one error shape and one log line naming the exception's type, with no alert:
the instance's alarm needs an alert sender, and how Change Manager's alerts are set up isn't
settled.

The middleware, from the outside in: a fresh request id, then the id bound into the log's context,
then the server error's answer, then FastAPI's handlers, which give a refused or invalid request
the one error shape. Each is the instance's own.
"""

from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from sds.instance.web.errors import answer_http_error, answer_invalid_request
from sds.instance.web.every_application import TELEMETRY_OFF, live_routes
from sds.instance.web.request_ids import HEADER, BindRequestId, refuse_every_given_id
from sds.instance.web.server_error_answer import ServerErrorAnswer


def change_manager_application(build: str | None) -> FastAPI:
    """`build` names the build this process runs, or is None when it's unknown."""
    application = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, telemetry=TELEMETRY_OFF)
    application.add_exception_handler(HTTPException, answer_http_error)
    application.add_exception_handler(RequestValidationError, answer_invalid_request)
    # Each added middleware wraps the ones added before it.
    application.add_middleware(ServerErrorAnswer)
    application.add_middleware(BindRequestId)
    application.add_middleware(
        CorrelationIdMiddleware, header_name=HEADER, validator=refuse_every_given_id
    )
    application.include_router(live_routes(build))
    return application
