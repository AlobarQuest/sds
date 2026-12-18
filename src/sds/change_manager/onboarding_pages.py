"""An onboarding's page in Change Manager (HQ decision D-174; rules 7 and 31): the footprint in
plain words, what's missing, each feature's readiness, and the client's answer, with the form to
approve or refuse it while it has none.

Everything shown is built from the onboarding's stored content alone, as the read gives it, and its
fingerprint is the one the caller computed from that content. Each value that isn't fixed text is
escaped, as `pages` escapes it; a value that isn't text where text is expected is shown as JSON.
The labels and plain words are `page_text`'s.

An onboarding's link is `ONBOARDING_PATH` and the member's name, percent-escaped whole, as a work's
is; a name no link can hold is listed without one. The Warden's view shows the same content, with
no form (`onboarding_shown`).
"""

import json
from collections.abc import Mapping
from typing import Any

from fastapi.responses import HTMLResponse

from sds.change_manager import page_text as text
from sds.change_manager.answer_form import CHOICE, FINGERPRINT, REASON
from sds.change_manager.caller import Choice, Onboarding
from sds.change_manager.pages import escaped, link_under, page
from sds.change_manager.sign_in_parts import HOME_PATH, ONBOARDING_PATH
from sds.instance.web.wire import FINGERPRINT_PREFIX


def onboarding_link(member: str) -> str | None:
    """The path of `member`'s onboarding page, or None for a name no link can hold."""
    return link_under(ONBOARDING_PATH, member)


def onboarding_answer_path(link: str) -> str:
    return f"{link}/answer"


def shown_onboarding_fingerprint(onboarding: Onboarding) -> str:
    """The onboarding's fingerprint as the read gave it, and as the form posts it."""
    return FINGERPRINT_PREFIX + onboarding.fingerprint.sha256


def onboardings_list(onboardings: tuple[Onboarding, ...]) -> str:
    """Each onboarding, linked to its page, marked when it waits for an answer; nothing for none."""
    if not onboardings:
        return ""
    items = "".join(f"<li>{_item(onboarding)}</li>" for onboarding in onboardings)
    return f"<h2>{text.ONBOARDINGS}</h2><ul>{items}</ul>"


def onboarding_page(onboarding: Onboarding) -> HTMLResponse:
    """One onboarding, and the form to answer it while it may be answered."""
    body = (
        f"<p>{text.ONBOARDING_ASKED}</p>{onboarding_shown(onboarding)}"
        f"{_answer_part(onboarding)}"
        f'<p><a href="{HOME_PATH}">{text.BACK}</a></p>'
    )
    return page(200, f"{text.ONBOARDING}: {onboarding.member}", body, signed_in=True)


def onboarding_shown(onboarding: Onboarding) -> str:
    """The onboarding's fingerprint, footprint, what's missing, and each feature's readiness, from
    its content alone."""
    content = onboarding.content
    fingerprint = escaped(shown_onboarding_fingerprint(onboarding))
    return (
        f"<p>{text.FINGERPRINT}: <code>{fingerprint}</code></p>"
        f"<h3>{text.ONBOARDING_FOOTPRINT}</h3>{_footprint(content['footprint'])}"
        f"<h3>{text.ONBOARDING_MISSING}</h3>{_missing(content['missing'])}"
        f"<h3>{text.ONBOARDING_READINESS}</h3>{_readiness(content['readiness'])}"
    )


def wardens_onboarding(onboarding: Onboarding) -> str:
    """The onboarding as the Warden's view shows it: its content and its answer, with no form."""
    answer = onboarding.answer
    said = (
        text.WARDENS_NOT_ANSWERED
        if answer is None
        else text.WARDENS_ONBOARDING_ANSWERED_TEXT.get(answer.answer, answer.answer)
    )
    return (
        f"<section><h3>{text.ONBOARDING}: {escaped(onboarding.member)}</h3>"
        f"{onboarding_shown(onboarding)}<p>{escaped(said)}</p>{_answered_by(onboarding)}</section>"
    )


def _item(onboarding: Onboarding) -> str:
    link = onboarding_link(onboarding.member)
    name = (
        f"{escaped(onboarding.member)} ({text.NO_LINK})"
        if link is None
        else f'<a href="{escaped(link)}">{escaped(onboarding.member)}</a>'
    )
    waiting = f" {text.WAITING}" if onboarding.may_answer else ""
    return f"{text.ONBOARDING}: {name}.{waiting}"


def _answer_part(onboarding: Onboarding) -> str:
    """The client's answer, or the form while it has none and its member has a link."""
    answer = onboarding.answer
    heading = f"<h2>{text.ONBOARDING_YOUR_ANSWER}</h2>"
    if answer is not None:
        said = text.ONBOARDING_ANSWERED_TEXT.get(answer.answer, answer.answer)
        return f"{heading}<p>{escaped(said)}</p>{_answered_by(onboarding)}"
    link = onboarding_link(onboarding.member)
    if link is None:
        return f"{heading}<p>{text.NO_LINK}</p>"
    fingerprint = escaped(shown_onboarding_fingerprint(onboarding))
    return (
        f"{heading}"
        f'<form method="post" action="{escaped(onboarding_answer_path(link))}">'
        f'<input type="hidden" name="{FINGERPRINT}" value="{fingerprint}">'
        f"<fieldset><legend>{text.YOUR_ANSWER}</legend>"
        f'<input type="radio" id="approve" name="{CHOICE}" value="{Choice.APPROVE.value}" required>'
        f'<label for="approve">{text.APPROVE}</label>'
        f'<input type="radio" id="refuse" name="{CHOICE}" value="{Choice.REFUSE.value}">'
        f'<label for="refuse">{text.REFUSE}</label></fieldset>'
        f'<label for="reason">{text.REASON}</label>'
        f'<textarea id="reason" name="{REASON}"></textarea>'
        f'<button type="submit">{text.SEND}</button></form>'
    )


def _answered_by(onboarding: Onboarding) -> str:
    answer = onboarding.answer
    if answer is None:
        return ""
    reason = "" if answer.reason is None else f"<p>{text.REASON}: {escaped(answer.reason)}</p>"
    return f"<p>{text.ANSWERED_BY}: {escaped(answer.by)}</p>{reason}"


def _footprint(footprint: Mapping[str, Any]) -> str:
    labels = text.FOOTPRINT_LABELS
    rows = {
        labels["repository"]: _said(f"{footprint['owner']}/{footprint['repository']}"),
        labels["resource"]: _said(footprint["resource"]),
        labels["npm"]: _yes_or_no(footprint["npm"]),
        labels["commands"]: _names(footprint["commands"]),
        labels["databases"]: _names(footprint["databases"]),
        labels["deploys"]: _deploys(footprint["deploys"]),
        labels["migrations"]: _migrations(footprint["migrations"]),
    }
    shown = "".join(f"<dt>{label}</dt><dd>{said}</dd>" for label, said in rows.items())
    return f"<dl>{shown}</dl>"


def _deploys(deploys: object) -> str:
    if deploys is None:
        return text.DOESNT_DEPLOY
    if not isinstance(deploys, Mapping):
        return _said(deploys)
    commit = f"{deploys['running_commit_host']}{deploys['running_commit_path']}"
    health = f"{deploys['health_host']}{deploys['health_path']}"
    return (
        f"{text.APP} {_said(deploys['app'])}. {text.RUNNING_COMMIT_AT} {_said(commit)}. "
        f"{text.HEALTH_AT} {_said(health)}."
    )


def _migrations(migrations: object) -> str:
    if migrations is None:
        return text.NONE
    if not isinstance(migrations, Mapping):
        return _said(migrations)
    return (
        f"{text.MIGRATION_COMMAND} {_said(migrations['command'])}, {text.MIGRATIONS_IN} "
        f"{_said(migrations['path'])}, {text.MIGRATIONS_ON} {_names(migrations['databases'])}."
    )


def _missing(missing: list[Mapping[str, Any]]) -> str:
    if not missing:
        return f"<p>{text.NOTHING_MISSING}</p>"
    items = "".join(
        f"<li>{_said(each['feature'])}: {_said(each['missing'])}. "
        f"{_said(text.ADDED_BY_TEXT.get(each['added_by'], each['added_by']))}</li>"
        for each in missing
    )
    return f"<ul>{items}</ul>"


def _readiness(readiness: list[Mapping[str, Any]]) -> str:
    if not readiness:
        return f"<p>{text.NO_READINESS}</p>"
    items = "".join(
        f"<li>{_said(each['feature'])}: "
        f"{_said(text.READINESS_TEXT.get(each['answer'], each['answer']))}</li>"
        for each in readiness
    )
    return f"<ul>{items}</ul>"


def _yes_or_no(value: object) -> str:
    if value is True:
        return text.YES
    if value is False:
        return text.NO
    return _said(value)


def _names(names: object) -> str:
    if isinstance(names, list) and all(type(name) is str for name in names):
        return escaped(", ".join(names)) if names else text.NONE
    return _said(names)


def _said(value: object) -> str:
    """Text, escaped; any other value as JSON, escaped."""
    if type(value) is str:
        return escaped(value)
    return f"<code>{escaped(json.dumps(value, ensure_ascii=False))}</code>"
