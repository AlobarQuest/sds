"""The page for each error a person can meet that no page of its own answers: an address with no
page, or that's used another way, a request a route refuses as invalid, an error nothing else
answers, and what the sign-in's routes refuse (`sign_in_routes`).

Each is plain words, what to do next, and links to the home page and the sign-in of whoever's
address it is (`own_pages.pages_at`). The request's id, which finds its log line, is behind the
closed control. No page repeats what was sent or what the error said. The statuses, and a 405's
`Allow`, are the ones the instance's own handlers give.

The health paths and the version are read by machines, so their errors stay the instance's one JSON
shape (`sds.instance.web.errors`), and so does the error of any other path under `HEALTH`.
"""

from typing import Final

from asgi_correlation_id import correlation_id
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from starlette.exceptions import HTTPException
from starlette.types import Scope

from sds.change_manager import page_text as text
from sds.change_manager.own_pages import OwnPages, pages_at
from sds.change_manager.pages import page
from sds.change_manager.shown import escaped, technical_detail
from sds.change_manager.sign_in_parts import LIVE_PATH, VERSION_PATH
from sds.instance.web import errors
from sds.instance.web.server_error_answer import error_in_json

# These pages have no form, so they send no address on, not even to Change Manager itself: the
# callback's holds the login service's code.
NO_REFERRER: Final = {"Referrer-Policy": "no-referrer"}
HEALTH: Final = LIVE_PATH.rpartition("/")[0]


def error_page(status: int, said: str, pages: OwnPages, *links: str) -> Response:
    """The page that says `said`, fixed text, with `links`, or, for none, the home page's and the
    sign-in's of `pages`."""
    shown = links or (pages.home_link(), pages.sign_in_link())
    body = f"<p>{escaped(said)}</p>{''.join(f'<p>{link}</p>' for link in shown)}{_request_id()}"
    response = page(status, pages.title, body, signed_in=False)
    response.headers.update(NO_REFERRER)
    return response


async def answer_http_error(request: Request, error: Exception) -> Response:
    """A route's refusal, or no route for the path or the method."""
    path = request.scope["path"]
    if not isinstance(error, HTTPException) or _is_a_machines(path):
        return await errors.answer_http_error(request, error)
    said = text.HTTP_ERRORS.get(error.status_code, text.NOTHING_DONE)
    response = error_page(error.status_code, said, pages_at(path))
    response.headers.update(error.headers or {})
    return response


async def answer_invalid_request(request: Request, error: Exception) -> Response:
    path = request.scope["path"]
    if not isinstance(error, RequestValidationError) or _is_a_machines(path):
        return await errors.answer_invalid_request(request, error)
    return error_page(422, text.NOTHING_DONE, pages_at(path))


def answer_server_error(scope: Scope) -> Response:
    """The 500 for an exception nothing else answers. It can't say whether something the person
    sent was recorded."""
    path = scope["path"]
    if _is_a_machines(path):
        return error_in_json(scope)
    return error_page(500, text.SERVER_ERROR, pages_at(path))


def _is_a_machines(path: str) -> bool:
    return path in {VERSION_PATH, HEALTH} or path.startswith(f"{HEALTH}/")


def _request_id() -> str:
    given = correlation_id.get()
    if given is None:
        return ""
    return technical_detail(f"<p>{text.REQUEST_ID} <code>{escaped(given)}</code></p>")
