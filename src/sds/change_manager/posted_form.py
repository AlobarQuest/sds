"""A form's body as it arrives at one of Change Manager's pages, checked before anything is read or
sent (rule 30): the client's forms and the Warden's take the same steps, in this order.

1. The request's `Origin` must be Change Manager's own (`sign_in_parts.from_its_own_origin`), or
   it's a 403.
2. The person's session, by the cookie of their own way in, or a 401 that says nothing was
   recorded.
3. The body, sent as a form (`answer_form.is_a_form`), or a 400, and under the cap, or a 413.
"""

from typing import Protocol

from fastapi import Request
from fastapi.responses import Response

from sds.change_manager import page_text as text
from sds.change_manager.answer_form import body_under_the_cap, is_a_form
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in_parts import from_its_own_origin
from sds.identity_and_secrets.values import SecretValue


class Says(Protocol):
    """Makes a page that says fixed text, as `pages.message` does for the client."""

    def __call__(self, status: int, said: str, *, signed_in: bool) -> Response: ...


async def form_body(
    request: Request, *, origin: str, sessions: Sessions, cookie: str, says: Says
) -> tuple[SecretValue, str | None, bytes] | Response:
    """The person's token, the session's id, and the form's body; or the page that refuses it."""
    if not from_its_own_origin(request.headers, origin):
        return says(403, text.ANOTHER_ORIGIN, signed_in=False)
    session_id = request.cookies.get(cookie)
    token = sessions.token_of(session_id)
    if token is None:
        return says(401, f"{text.NOT_SIGNED_IN} {text.NOTHING_RECORDED}", signed_in=False)
    if not is_a_form(request.headers):
        return says(400, text.NOT_A_FORM, signed_in=True)
    body = await body_under_the_cap(request.stream())
    if body is None:
        return says(413, text.TOO_LARGE, signed_in=True)
    return token, session_id, body
