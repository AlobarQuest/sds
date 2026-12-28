"""Change Manager's pages, as plain HTML built with the standard library: no template, no script, no
style, and nothing loaded from anywhere.

A work's page has, while the read says the person may cancel the work, a form to cancel it, with a
box to confirm (D-109, `act_forms`). It has, after where it stands, a form to accept the round and
one not to accept it with a reason, when the read says the person may (D-132). The work's entries
already show what was made, so the section adds no second view of it.

The home page lists the works that wait for the person first, in a list of their own, on every page
of the list, then one page of all the works, newest first, with links to the newer and older pages.
Each work there is its title, which says what it does, and whether it waits (`works_list`, which the
Warden's view shares).

A person reads sentences: each entry says what happened and who did it (`entry_text`), where a work
stands is said in words, and a proposal version's parts are in plain view under their labels
(`version_shown`). The technical detail, such as a work's name, an entry's row, a fingerprint, and a
commit, is behind a control that's closed at first (`shown.technical_detail`).

Every value that isn't fixed text is escaped (`shown.escaped`).

A work's link is `/works/` and its name, percent-escaped whole (`own_pages.link_to`). A work with a
name no link can hold is listed without one.

A page that says a form wasn't taken holds what was typed in it, and a page opened again from there
has it in the form's boxes (`typed_text`).

Every page has `PAGE_HEADERS`. `Referrer-Policy: same-origin`, not `no-referrer`: under
`no-referrer` a browser's form POST sends `Origin: null`, and the answer route refuses every
request that isn't from Change Manager's own origin. A signed-in page has the sign-out form.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Final

from fastapi.responses import HTMLResponse

from sds.change_manager import acceptance_form, act_text
from sds.change_manager import page_text as text
from sds.change_manager.act_forms import CANCEL_FORM
from sds.change_manager.answer_form import CHOICE, FINGERPRINT, REASON
from sds.change_manager.caller import Acceptance, Choice
from sds.change_manager.entry_text import (
    STAGE_TEXT,
    TO_THE_CLIENT,
    UNKNOWN_STAGE,
    Voice,
    moment,
    news,
    sentence,
)
from sds.change_manager.own_pages import CLIENTS_PAGES, OwnPages, link_to
from sds.change_manager.reading import ListedWork, Page, Place, UnreadWork, Version, Work
from sds.change_manager.shown import escaped, exact_columns, technical_detail
from sds.change_manager.sign_in_parts import HOME_PATH, SIGN_OUT_PATH
from sds.change_manager.typed_text import NOTHING_TYPED, Boxes, Typed, reopened, text_area
from sds.change_manager.version_shown import shown_fingerprint, version_shown
from sds.instance.web.wire import CANCEL, PAGE, THE_CLIENT

PAGE_HEADERS: Final = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
}

# A stage's outcome in the record, for a stage that had nothing to do.
NOTHING_NEEDED: Final = "nothing was needed"
# The stages that change anything.
WHERE_IT_CHANGES: Final = frozenset({"Make", "Release"})
type Entries = Sequence[Mapping[str, object]]


def answer_path(work_link: str, number: int | str) -> str:
    return f"{work_link}/versions/{number}/answer"


def answer_box(number: int | str) -> str:
    """The id of the reason's box on the form to answer version `number`."""
    return f"reason-{number}"


def acceptance_box(round: int | str) -> str:
    """The id of the reason's box on the form not to accept `round`: a reason typed about one round
    is never put in the form for another."""
    return f"acceptance-reason-{round}"


def acceptance_path(work_link: str, round: int | str) -> str:
    return f"{work_link}/rounds/{round}/acceptance"


def cancel_path(work_link: str) -> str:
    return f"{work_link}/{CANCEL}"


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


def message(
    status: int,
    said: str,
    *,
    signed_in: bool,
    back: str | None = None,
    typed: Typed | None = None,
    still_here: str = text.STILL_HERE,
) -> HTMLResponse:
    """The client's page that says `said`: `said_page` with a link home, or `signed_out`."""
    if not signed_in:
        return signed_out(status, said, CLIENTS_PAGES, back, typed)
    return said_page(status, text.TITLE, said, CLIENTS_PAGES.home_link(), typed, still_here)


def said_page(
    status: int,
    title: str,
    said: str,
    link: str,
    typed: Typed | None = None,
    still_here: str = text.STILL_HERE,
) -> HTMLResponse:
    """A signed-in person's page that says `said`, fixed text, with what they typed, if anything,
    after `still_here`, and `link`."""
    kept = "" if typed is None else f"<p>{still_here}</p>{typed.form()}"
    return page(status, title, f"<p>{escaped(said)}</p>{kept}<p>{link}</p>", signed_in=True)


def signed_out(
    status: int, said: str, pages: OwnPages, back: str | None = None, typed: Typed | None = None
) -> HTMLResponse:
    """A page that says `said`, fixed text, with a link to sign in and return to `back`. With text
    the person typed, that link opens beside the page, which holds the text."""
    if typed is None:
        rest = f"<p>{pages.sign_in_link(back)}</p>"
    else:
        rest = (
            f"<p>{text.SIGN_IN_THEN_GO_BACK}</p><p>{pages.sign_in_beside(back)}</p>{typed.form()}"
        )
    return page(status, pages.title, f"<p>{escaped(said)}</p>{rest}", signed_in=False)


def signed_out_home() -> HTMLResponse:
    return signed_out(200, text.SIGNED_OUT, CLIENTS_PAGES)


def works_page(listed: Page, waiting_too: str, beside: str) -> HTMLResponse:
    """The works that wait for the person, then `waiting_too`, the onboardings and exposed
    credentials that wait for them, then `beside`, the link to their directives and what's answered,
    both already escaped; then a page of all the works, each linked to its page, and each work met
    that couldn't be read."""
    waiting = works_list(text.WAITING_WORKS, listed.waiting, _work_item)
    works = works_list(text.ALL_WORKS, listed.works, _work_item)
    works = works or no_works(listed, text.NO_WORKS)
    works += page_links(HOME_PATH, listed) + unread_list(listed.unread)
    body = waiting + waiting_too + beside + works
    return page(200, text.YOUR_WORKS, body, signed_in=True)


def works_list(
    heading: str, works: tuple[ListedWork, ...], item: Callable[[ListedWork], str]
) -> str:
    """The works under `heading`, each as `item` shows it, already escaped; nothing for none."""
    if not works:
        return ""
    return f"<h2>{heading}</h2><ul>{''.join(f'<li>{item(work)}</li>' for work in works)}</ul>"


def no_works(listed: Page, said: str) -> str:
    """For a page that lists no work: `said`, that there are none, only when the list has one page
    and nothing on it was unread."""
    if listed.pages == 1 and not listed.unread:
        return f"<p>{said}</p>"
    return f"<p>{text.NO_WORKS_ON_THIS_PAGE}</p>"


def page_links(path: str, listed: Page) -> str:
    """Which page of the list at `path` this is, with links to the ones beside it; nothing when
    there's only one."""
    if listed.pages == 1:
        return ""
    number = listed.number
    links = [f"{text.PAGE} {number} {text.PAGE_OF} {listed.pages}"]
    if number > 1:
        links.append(f'<a href="{path}?{PAGE}={number - 1}">{text.NEWER}</a>')
    if number < listed.pages:
        links.append(f'<a href="{path}?{PAGE}={number + 1}">{text.OLDER}</a>')
    return f"<nav><p>{' '.join(links)}</p></nav>"


def linked(link: str | None, name: str) -> str:
    """`name`, linked to its page, or saying that no link can hold it."""
    if link is None:
        return f"{escaped(name)} ({text.NO_LINK})"
    return f'<a href="{escaped(link)}">{escaped(name)}</a>'


def unread_list(unread: tuple[UnreadWork, ...]) -> str:
    """Each work that couldn't be read, by why in fixed text, with its name behind the control;
    nothing for none."""
    if not unread:
        return ""
    items = "".join(
        f"<li>{text.A_WORK} {escaped(why_unread(one))}{work_named(one.work)}</li>" for one in unread
    )
    return f"<h2>{text.UNREAD_WORKS}</h2><ul>{items}</ul>"


def work_named(work: str) -> str:
    """The work's name in the record, behind the control."""
    return technical_detail(f"<p>{text.WORKS_NAME} {escaped(work)}</p>")


def why_unread(work: UnreadWork) -> str:
    return text.UNREAD_TEXT.get(work.why, text.UNREAD_OTHERWISE)


def work_page(work: Work, boxes: Boxes = NOTHING_TYPED) -> HTMLResponse:
    """One work: its member, where it stands, its acceptance, its proposal versions, and what
    happened; with `boxes`, what was typed, in its forms."""
    voice = TO_THE_CLIENT
    versions = "".join(_version(work, version, boxes) for version in work.versions)
    body = (
        f"<p>{escaped(work.client)}: {escaped(member_shown(work.member, voice))}</p>"
        f"<h2>{text.WHERE_IT_STANDS}</h2>{where_shown(work, voice)}"
        f"{_acceptance(work, boxes)}{_cancel(work)}"
        f"<h2>{text.VERSIONS}</h2>{versions or f'<p>{text.NO_VERSIONS}</p>'}"
        f"<h2>{text.WHAT_HAPPENED}</h2>{entries_shown(work, voice)}"
        f"{work_named(work.work)}"
        f'<p><a href="{HOME_PATH}">{text.BACK}</a></p>'
    )
    return page(200, work.title, reopened(body, boxes), signed_in=True)


def _work_item(work: ListedWork) -> str:
    waiting = f". {text.WAITING}" if work.waits_for == THE_CLIENT else ""
    whose = f" ({text.THE_CLIENTS_INSTANCE})" if work.member is None else ""
    return f"{linked(link_to(work.work), work.title)}{whose}{waiting}"


def member_shown(member: str | None, voice: Voice) -> str:
    """A work's member, or, for the client's instance's own work, the instance."""
    return voice.instance if member is None else member


def entries_shown(work: Work, voice: Voice) -> str:
    """What happened to the work: each entry as a sentence, in order, with the row itself behind the
    control; or fixed text for none."""
    entries = "".join(f"<li>{_entry(entry, voice)}</li>" for entry in work.entries)
    return f"<ol>{entries}</ol>" if entries else f"<p>{text.NOTHING_HAPPENED}</p>"


def _entry(entry: Mapping[str, object], voice: Voice) -> str:
    at = moment(entry)
    when = "" if at is None else f"{at}: "
    return f"{when}{escaped(sentence(entry, voice))}{technical_detail(exact_columns(entry))}"


def where_shown(work: Work, voice: Voice) -> str:
    """Where the work stands, and the latest entry that says something of its own."""
    shown = place_shown(work.place, work.entries)
    latest = news(work.entries)
    if latest is None:
        return shown
    return f"{shown}<p>{text.LATEST} {escaped(sentence(latest, voice))}</p>"


def place_shown(place: Place | None, entries: Entries = ()) -> str:
    """Where the work stands, in sentences, or fixed text for work that hasn't reached a stage.
    After a rollback the default branch doesn't hold yet, it says which version runs, and for closed
    work what the close left behind. The read's own values are behind the control."""
    if place is None:
        return f"<p>{text.NOT_IN_THE_FLOW}</p>"
    commit = place.runs_while_the_branch_catches_up
    said = [] if commit is None else [text.ROLLED_BACK_TO, text.BRANCH_CATCHES_UP]
    said += [*_left_behind(place), *_status(place, entries)]
    held = {
        "stage": place.stage,
        "round": place.round,
        "finished": place.finished,
        "stopped": place.stopped,
        "cancelled": place.cancelled,
        "closed": place.closed,
    }
    if commit is not None:
        held[text.RUNNING_COMMIT] = commit
    shown = "".join(f"<p>{escaped(each)}</p>" for each in said)
    return shown + technical_detail(exact_columns(held))


def _status(place: Place, entries: Entries) -> list[str]:
    ended = place.finished and not place.stopped
    if ended:
        said = [_how_it_ended(entries)]
    else:
        said = [f"{text.STANDS_AT} {STAGE_TEXT.get(place.stage, UNKNOWN_STAGE)}."]
    said.append(f"{text.ROUND} {place.round}. {text.ROUND_SAYS}")
    if place.stopped:
        said.append(text.IS_STOPPED)
    if place.cancelled:
        said.append(text.IS_CANCELLED)
    if place.closed:
        said.append(text.IS_CLOSED)
    if ended:
        said.append(text.IS_FINISHED)
    elif place.cancelled or place.closed:
        said.append(text.MAY_HAVE_STEPS_LEFT)
    elif not place.stopped:
        said.append(text.ISNT_FINISHED)
    return said


def _how_it_ended(entries: Entries) -> str:
    """That the work ended, and how, where its entries say so: with a result that wasn't accepted,
    or with nothing needed at Make and at Release, so nothing was changed. The stage it ended at
    would say what happens there, which didn't."""
    if any(entry.get("kind") == "NotAccepted" for entry in entries):
        return text.ENDED_NOT_ACCEPTED
    outcomes = {
        (entry.get("stage"), body.get("outcome"))
        for entry in entries
        if entry.get("kind") == "StageLine"
        and entry.get("stage") in WHERE_IT_CHANGES
        and isinstance(body := entry.get("body"), Mapping)
    }
    unchanged = outcomes == {(stage, NOTHING_NEEDED) for stage in WHERE_IT_CHANGES}
    return text.ENDED_UNCHANGED if unchanged else text.ENDED


def _left_behind(place: Place) -> list[str]:
    """What the instance says a close left merged or changed and not live, or that SDS couldn't
    check; nothing when it left nothing."""
    said: list[str] = []
    if place.merged_but_not_deployed is None:
        said.append(text.MERGE_COULDNT_CHECK)
    elif place.merged_but_not_deployed:
        said.append(text.MERGED_NOT_LIVE)
    settings = place.setting_changed_but_not_deployed
    if settings is None:
        said.append(text.SETTINGS_COULDNT_CHECK)
    elif settings:
        said.append(f"{text.SETTINGS_NOT_DEPLOYED} {', '.join(settings)}.")
    return said


def _acceptance(work: Work, boxes: Boxes) -> str:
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
        f"{text_area(acceptance_box(place.round), text.REASON, REASON, boxes)}"
        f'<button type="submit">{text.NOT_ACCEPT}</button></form>'
    )


def _cancel(work: Work) -> str:
    """The form to cancel the work, when the person may and the work has a link; else nothing."""
    link = link_to(work.work)
    if link is None or work.place is None or CANCEL not in work.place.may_do:
        return ""
    return f"<h2>{act_text.CANCEL_HEADING}</h2>{CANCEL_FORM.shown(escaped(cancel_path(link)))}"


def _version(work: Work, version: Version, boxes: Boxes) -> str:
    return (
        f"<section><h3>{text.VERSION} {version.number}</h3>{version_shown(version, TO_THE_CLIENT)}"
        f"{_answer_form(work, version, shown_fingerprint(version), boxes)}</section>"
    )


def _answer_form(work: Work, version: Version, fingerprint: str, boxes: Boxes) -> str:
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
        f"{text_area(answer_box(number), text.REASON, REASON, boxes)}"
        f'<button type="submit">{text.SEND}</button></form>'
    )
