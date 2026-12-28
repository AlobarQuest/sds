"""A form's body as it arrives at one of Change Manager's pages, checked before anything is read or
sent (rule 30): the client's forms and the Warden's take the same steps, in this order.

1. The request's `Origin` must be Change Manager's own (`sign_in_parts.from_its_own_origin`), or
   it's a 403.
2. The person's session, by the cookie of their own way in, or a 401 that says nothing was
   recorded.
3. The body, sent as a form (`answer_form.is_a_form`), or a 400, and under the cap, or a 413.

A form with text a person types keeps it for them (`typed_text`): signed out, its body is read
under the same cap, for the 401 to hold the text, and so does each later page that says the form
wasn't taken. A form without any, signed out, has its body left unread. Only a body that's past the
origin's check and the cap gives its text back, and only in the fields its form has.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Protocol

from fastapi import Request
from fastapi.responses import Response

from sds.change_manager import page_text as text
from sds.change_manager.answer_form import body_under_the_cap, is_a_form
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in_parts import from_its_own_origin
from sds.change_manager.typed_text import Typed
from sds.identity_and_secrets.values import SecretValue


class Says(Protocol):
    """Makes a page that says fixed text, as `pages.message` does for the client, holding what was
    typed, if anything, after `still_here`."""

    def __call__(
        self,
        status: int,
        said: str,
        *,
        signed_in: bool,
        typed: Typed | None = None,
        still_here: str = text.STILL_HERE,
    ) -> Response: ...


@dataclass(frozen=True)
class Visit:
    """A signed-in person's request: their token, their session's id, and what makes a page that
    says why the request got nothing."""

    token: SecretValue = field(repr=False)
    session_id: str | None = field(repr=False)
    says: Says = field(repr=False)


def visit_of(request: Request, sessions: Sessions, cookie: str, says: Says) -> Visit | None:
    """The visit of the person whose session `cookie` names, or None when they're signed out."""
    session_id = request.cookies.get(cookie)
    token = sessions.token_of(session_id)
    return None if token is None else Visit(token, session_id, says)


async def form_body(
    request: Request,
    *,
    origin: str,
    sessions: Sessions,
    cookie: str,
    says: Says,
    typed_in: Callable[[bytes], Typed | None] | None = None,
) -> tuple[Visit, bytes] | Response:
    """The person's visit and the form's body; or the page that refuses it. `typed_in` gives what
    was typed in a body, for a form that has text: the visit's pages then hold it."""
    if not from_its_own_origin(request.headers, origin):
        return says(403, text.ANOTHER_ORIGIN, signed_in=False)
    visit = visit_of(request, sessions, cookie, says)
    sent_as_a_form = is_a_form(request.headers)
    body = None
    if sent_as_a_form and (visit is not None or typed_in is not None):
        body = await body_under_the_cap(request.stream())
    if body is not None and typed_in is not None:
        says = partial(says, typed=typed_in(body))
    if visit is None:
        said = f"{text.NOT_SIGNED_IN} {text.NOTHING_RECORDED}"
        if sent_as_a_form and typed_in is not None and body is None:
            said = f"{said} {text.TOO_LARGE}"
        return says(401, said, signed_in=False)
    if not sent_as_a_form:
        return says(400, text.NOT_A_FORM, signed_in=True)
    if body is None:
        return says(413, text.TOO_LARGE, signed_in=True)
    return replace(visit, says=says), body
