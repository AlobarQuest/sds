"""Change Manager's pages, as plain HTML built with the standard library: no template, no script, no
style, and nothing loaded from anywhere.

A work's page has, after where it stands, a form to accept the round and one not to accept it with
a reason, when the read says the person may (D-132). The work's entries already show what was
made, so the section adds no second view of it.

Every value that isn't fixed text is escaped with `html.escape(value, quote=True)`: a work's name,
its member, its place, each entry's columns and values, each part of a version's content, and its
fingerprint. A value that isn't text is shown as JSON, then escaped. A version's parts are shown
under their labels (`page_text.PART_LABELS`), from its content alone (rule 31).

JSON can give text UTF-8 can't encode, a lone surrogate, and a page can't hold it, so each such
character is shown as `?`.

A work's link is `/works/` and its name, percent-escaped whole (`link_to`), so any name goes into
one path segment; a route undoes the escapes. A name that's empty, `.`, or `..` would be undone by
the browser as a dot segment, or name no page, and a name UTF-8 can't encode can't be escaped, so
such a work is listed without a link.

Every page has `PAGE_HEADERS`. `Referrer-Policy: same-origin`, not `no-referrer`: under
`no-referrer` a browser's form POST sends `Origin: null`, and the answer route refuses every
request that isn't from Change Manager's own origin. A signed-in page has the sign-out form.
"""

import html
import json
from collections.abc import Mapping
from typing import Final
from urllib.parse import quote

from fastapi.responses import HTMLResponse

from sds.change_manager import acceptance_form
from sds.change_manager import page_text as text
from sds.change_manager.answer_form import CHOICE, FINGERPRINT, REASON
from sds.change_manager.caller import Acceptance, Choice
from sds.change_manager.reading import Place, UnreadWork, Version, Work
from sds.change_manager.sign_in_parts import HOME_PATH, SIGN_IN_PATH, SIGN_OUT_PATH, WORKS_PATH
from sds.instance.web.wire import FINGERPRINT_PREFIX

PAGE_HEADERS: Final = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
}
NO_LINK_NAMES: Final = frozenset({"", ".", ".."})


def link_to(work: str) -> str | None:
    """The path of `work`'s page, or None for a name no link can hold."""
    return link_under(WORKS_PATH, work)


def link_under(path: str, name: str) -> str | None:
    """`path` and `name`, percent-escaped whole, or None for a name no link can hold."""
    if name in NO_LINK_NAMES or _shown_text(name) != name:
        return None
    return f"{path}/{quote(name, safe='')}"


def answer_path(work_link: str, number: int) -> str:
    return f"{work_link}/versions/{number}/answer"


def acceptance_path(work_link: str, round: int) -> str:
    return f"{work_link}/rounds/{round}/acceptance"


def shown_fingerprint(version: Version) -> str:
    """The version's fingerprint as the read gave it, and as the form posts it."""
    return FINGERPRINT_PREFIX + version.fingerprint.sha256


def page(status: int, title: str, body: str, *, signed_in: bool) -> HTMLResponse:
    """A page with `title` and `body`, already escaped, and the sign-out form when `signed_in`."""
    sign_out = (
        f'<form method="post" action="{SIGN_OUT_PATH}">'
        f'<button type="submit">{text.SIGN_OUT}</button></form>'
        if signed_in
        else ""
    )
    document = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escaped(title)} - {text.TITLE}</title></head>"
        f"<body><header><p>{text.TITLE}</p>{sign_out}</header>"
        f"<main><h1>{escaped(title)}</h1>{body}</main></body></html>"
    )
    return HTMLResponse(document, status_code=status, headers=PAGE_HEADERS)


def message(status: int, said: str, *, signed_in: bool) -> HTMLResponse:
    """A page that says `said`, fixed text, with a link home when `signed_in`, and a link to sign
    in when not."""
    link = (
        f'<a href="{HOME_PATH}">{text.BACK}</a>'
        if signed_in
        else f'<a href="{SIGN_IN_PATH}">{text.SIGN_IN}</a>'
    )
    return page(status, text.TITLE, f"<p>{escaped(said)}</p><p>{link}</p>", signed_in=signed_in)


def signed_out_home() -> HTMLResponse:
    body = f'<p>{text.SIGNED_OUT}</p><p><a href="{SIGN_IN_PATH}">{text.SIGN_IN}</a></p>'
    return page(200, text.TITLE, body, signed_in=False)


def works_page(
    works: tuple[Work, ...], unread: tuple[UnreadWork, ...], before: str = ""
) -> HTMLResponse:
    """Every work, each linked to its page, and each work that couldn't be read, after `before`,
    the lists of the client's exposed credentials and onboardings, already escaped."""
    listed = "".join(f"<li>{_work_item(work)}</li>" for work in works)
    body = f"<ul>{listed}</ul>" if works else f"<p>{text.NO_WORKS}</p>"
    return page(200, text.YOUR_WORKS, before + body + unread_list(unread), signed_in=True)


def unread_list(unread: tuple[UnreadWork, ...]) -> str:
    """Each work that couldn't be read, by its name and why in fixed text; nothing for none."""
    if not unread:
        return ""
    why = text.UNREAD_TEXT.get
    items = "".join(
        f"<li>{escaped(one.work)}: {escaped(why(one.why, text.UNREAD_OTHERWISE))}</li>"
        for one in unread
    )
    return f"<h2>{text.UNREAD_WORKS}</h2><ul>{items}</ul>"


def work_page(work: Work) -> HTMLResponse:
    """One work: its member, where it stands, its acceptance, its proposal versions, and what
    happened."""
    versions = "".join(_version(work, version) for version in work.versions)
    body = (
        f"<p>{escaped(work.client)}: {escaped(_member(work))}</p>"
        f"<h2>{text.WHERE_IT_STANDS}</h2>{place_shown(work.place)}"
        f"{_acceptance(work)}"
        f"<h2>{text.VERSIONS}</h2>{versions or f'<p>{text.NO_VERSIONS}</p>'}"
        f"<h2>{text.WHAT_HAPPENED}</h2>{entries_shown(work)}"
        f'<p><a href="{HOME_PATH}">{text.BACK}</a></p>'
    )
    return page(200, work.work, body, signed_in=True)


def _work_item(work: Work) -> str:
    link = link_to(work.work)
    name = (
        f"{escaped(work.work)} ({text.NO_LINK})"
        if link is None
        else f'<a href="{escaped(link)}">{escaped(work.work)}</a>'
    )
    may_accept = work.place is not None and work.place.may_accept
    may_answer = any(version.may_answer for version in work.versions)
    waiting = f" {text.WAITING}" if may_accept or may_answer else ""
    return f"{name}: {escaped(_member(work))}.{waiting}"


def _member(work: Work) -> str:
    """The work's member, or, for the client's instance's own work, the instance."""
    return text.THE_CLIENTS_INSTANCE if work.member is None else work.member


def entries_shown(work: Work) -> str:
    """What happened to the work: each entry's columns, in order, or fixed text for none."""
    entries = "".join(f"<li>{_columns(entry)}</li>" for entry in work.entries)
    return f"<ol>{entries}</ol>" if entries else f"<p>{text.NOTHING_HAPPENED}</p>"


def place_shown(place: Place | None) -> str:
    """Where the work stands, or fixed text for work that hasn't reached a stage. After a rollback
    the default branch doesn't hold yet, it says which version runs."""
    if place is None:
        return f"<p>{text.NOT_IN_THE_FLOW}</p>"
    return _rolled_back(place.runs_while_the_branch_catches_up) + _columns(
        {
            "stage": place.stage,
            "round": place.round,
            "finished": place.finished,
            "stopped": place.stopped,
            "cancelled": place.cancelled,
            "closed": place.closed,
        }
    )


def _rolled_back(commit: str | None) -> str:
    if commit is None:
        return ""
    return (
        f"<p>{text.ROLLED_BACK_TO} <code>{escaped(commit)}</code></p>"
        f"<p>{text.BRANCH_CATCHES_UP}</p>"
    )


def _acceptance(work: Work) -> str:
    """The forms to accept and not to accept the round, when the person may accept it and the work
    has a link; fixed text for a round answered or a fact unread; and nothing otherwise."""
    place = work.place
    if place is None:
        return ""
    if not place.may_accept:
        why = text.CANT_ACCEPT_TEXT.get(place.refusal or "")
        return "" if why is None else f"<h2>{text.ACCEPTANCE_HEADING}</h2><p>{escaped(why)}</p>"
    link = link_to(work.work)
    if link is None:
        return f"<h2>{text.ACCEPTANCE_HEADING}</h2><p>{text.NO_LINK}</p>"
    action = escaped(acceptance_path(link, place.round))
    hidden = f'<input type="hidden" name="{acceptance_form.ACCEPTANCE}"'
    return (
        f"<h2>{text.ACCEPTANCE_HEADING}</h2><p>{text.ACCEPTANCE_ASKED}</p>"
        f'<form method="post" action="{action}">{hidden} value="{Acceptance.ACCEPT.value}">'
        f'<button type="submit">{text.ACCEPT}</button></form>'
        f'<form method="post" action="{action}">{hidden} value="{Acceptance.NOT_ACCEPT.value}">'
        f'<label for="acceptance-reason">{text.REASON}</label>'
        f'<textarea id="acceptance-reason" name="{REASON}"></textarea>'
        f'<button type="submit">{text.NOT_ACCEPT}</button></form>'
    )


def _version(work: Work, version: Version) -> str:
    return (
        f"<section><h3>{text.VERSION} {version.number}</h3>{version_shown(version)}"
        f"{_answer_form(work, version, shown_fingerprint(version))}</section>"
    )


def version_shown(version: Version) -> str:
    """A proposal version's fingerprint and its parts under their labels, from its content alone."""
    content = version.content
    parts = "".join(
        f"<dt>{label}</dt><dd>{_value(content[part])}</dd>"
        for part, label in text.PART_LABELS.items()
    )
    fingerprint = escaped(shown_fingerprint(version))
    return f"<p>{text.FINGERPRINT}: <code>{fingerprint}</code></p><dl>{parts}</dl>"


def _answer_form(work: Work, version: Version, fingerprint: str) -> str:
    """The form, when the person may answer the version and its work has a link; otherwise why
    not, in fixed text."""
    link = link_to(work.work)
    if not version.may_answer:
        why = text.CANT_ANSWER_TEXT.get(version.refusal or "", text.CANT_ANSWER_OTHERWISE)
        return f"<p>{escaped(why)}</p>"
    if link is None:
        return f"<p>{text.NO_LINK}</p>"
    number = version.number
    return (
        f'<form method="post" action="{escaped(answer_path(link, number))}">'
        f'<input type="hidden" name="{FINGERPRINT}" value="{escaped(fingerprint)}">'
        f"<fieldset><legend>{text.YOUR_ANSWER}</legend>"
        f'<input type="radio" id="approve-{number}" name="{CHOICE}"'
        f' value="{Choice.APPROVE.value}" required>'
        f'<label for="approve-{number}">{text.APPROVE}</label>'
        f'<input type="radio" id="refuse-{number}" name="{CHOICE}" value="{Choice.REFUSE.value}">'
        f'<label for="refuse-{number}">{text.REFUSE}</label></fieldset>'
        f'<label for="reason-{number}">{text.REASON}</label>'
        f'<textarea id="reason-{number}" name="{REASON}"></textarea>'
        f'<button type="submit">{text.SEND}</button></form>'
    )


def _columns(columns: Mapping[str, object]) -> str:
    rows = "".join(
        f"<dt>{escaped(name)}</dt><dd>{_value(value)}</dd>" for name, value in columns.items()
    )
    return f"<dl>{rows}</dl>"


def _value(value: object) -> str:
    if type(value) is str:
        return escaped(value)
    return f"<pre>{escaped(json.dumps(_plain(value), ensure_ascii=False, indent=2))}</pre>"


def _plain(value: object) -> object:
    """A frozen JSON value as JSON can write it: each mapping a dict and each tuple a list."""
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if type(value) is tuple or type(value) is list:
        return [_plain(item) for item in value]
    return value


def escaped(value: str) -> str:
    """`value` as page text: each character UTF-8 can't encode shown as `?`, then HTML-escaped."""
    return html.escape(_shown_text(value), quote=True)


def _shown_text(value: str) -> str:
    """`value`, with each character UTF-8 can't encode shown as `?`."""
    return value.encode("utf-8", errors="replace").decode("utf-8")
