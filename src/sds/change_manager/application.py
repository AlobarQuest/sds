"""Change Manager's web application, built from its arguments alone.

It reads no environment variable and no setting, configures no logging, starts no server, and
listens on nothing: Change Manager's entry point does those, and builds the sign-in's parts, the
pending sign-ins, the sessions, and the caller it's given. The one clock it reads itself ages the
credential check's kept answer. FastAPI's docs and schema routes are off, and so is its telemetry,
as in the instance's application. A path is answered only as it's spelled: another spelling, with or
without a final slash, is a 404, never a redirect that would hold its query.

It mounts `/health/live`, `/version`, which gives the build in the one field the model names for an
app's running commit (D-142), the check of its credential (`credential_check`), which a rotation
asks, the sign-in's routes (`sign_in_routes`) for the client's way in and the Warden's, sign-out,
the client's pages (`page_routes`, `directive_routes`), which read and answer through the caller,
and the Warden's pages (`wardens_view`), which read, and act only as the Warden. The client's and
the Warden's sign-ins each have their own pending sign-ins, sealed with its own key, and sessions.
Sign-out and every form take a POST only from Change Manager's own origin, `SignInParts.origin`.
There's no `/health/ready`: Change Manager has no database, and what ready would mean for it isn't
settled. An exception nothing else answers gets the server error's answer, a 500 and one log line
naming the exception's type, with no alert: the instance's alarm needs an alert sender, and how
Change Manager's alerts are set up isn't settled.

The middleware, from the outside in: a fresh request id, then the id bound into the log's context,
then the server error's answer, then FastAPI's handlers for a refused or invalid request. The
middleware is the instance's own. The errors' answers are Change Manager's (`error_pages`): a page
with the request id for a person's browser, and the instance's one JSON error shape at the paths
that machines read.
"""

from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import APIRouter, FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from sds.change_manager.caller import Caller
from sds.change_manager.credential_check import credential_check_route
from sds.change_manager.directive_routes import directive_routes
from sds.change_manager.error_pages import (
    answer_http_error,
    answer_invalid_request,
    answer_server_error,
)
from sds.change_manager.page_routes import page_routes
from sds.change_manager.pending_sign_ins import PendingSignIns
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in import SignIn
from sds.change_manager.sign_in_parts import VERSION_PATH, SignInParts
from sds.change_manager.sign_in_routes import (
    WARDENS_WAY,
    clients_way,
    sign_in_routes,
    sign_out_route,
)
from sds.change_manager.wardens_view import WardensSignIn, wardens_page_routes
from sds.instance.build_commit import COMMIT_FIELD
from sds.instance.web.every_application import TELEMETRY_OFF, live_routes
from sds.instance.web.request_ids import HEADER, BindRequestId, refuse_every_given_id
from sds.instance.web.server_error_answer import ServerErrorAnswer


def change_manager_application(
    build: str | None,
    *,
    sign_in_parts: SignInParts,
    pending: PendingSignIns,
    sessions: Sessions,
    caller: Caller,
    wardens: WardensSignIn,
) -> FastAPI:
    """`build` names the build this process runs, or is None when it's unknown. A client's sign-in
    goes to the login service `sign_in_parts` name, is sealed by `pending`, and ends in one of
    `sessions`; the Warden's goes the way `wardens` says. The pages read and answer through
    `caller`, with the token a session holds."""
    application = FastAPI(
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
        telemetry=TELEMETRY_OFF,
    )
    application.add_exception_handler(HTTPException, answer_http_error)
    application.add_exception_handler(RequestValidationError, answer_invalid_request)
    # Each added middleware wraps the ones added before it.
    application.add_middleware(ServerErrorAnswer, answer=answer_server_error)
    application.add_middleware(BindRequestId)
    application.add_middleware(
        CorrelationIdMiddleware, header_name=HEADER, validator=refuse_every_given_id
    )
    application.include_router(live_routes(build))
    application.include_router(_version_route(build))
    application.include_router(credential_check_route(caller))
    clients = clients_way(sign_in_parts.callback_path)
    application.include_router(sign_in_routes(SignIn(sign_in_parts, pending), sessions, clients))
    wardens_sign_in = SignIn(wardens.parts, wardens.pending)
    application.include_router(sign_in_routes(wardens_sign_in, wardens.sessions, WARDENS_WAY))
    signed_in = ((sessions, clients), (wardens.sessions, WARDENS_WAY))
    application.include_router(
        sign_out_route(sign_in_parts.origin, signed_in, sign_in_parts.end_session_address)
    )
    application.include_router(page_routes(caller, sessions, sign_in_parts.origin))
    application.include_router(directive_routes(caller, sessions, sign_in_parts.origin))
    application.include_router(wardens_page_routes(caller, wardens.sessions, sign_in_parts.origin))
    return application


def _version_route(build: str | None) -> APIRouter:
    routes = APIRouter()

    @routes.get(VERSION_PATH)
    def version() -> dict[str, str | None]:
        return {COMMIT_FIELD: build}

    return routes
