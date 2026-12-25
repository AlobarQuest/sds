"""An onboarding's page in Change Manager (HQ decision D-174; rules 7 and 31): the footprint in
plain words, what's created once the client approves, what taking over an app that already runs
would take, what's missing, each feature's readiness with whether it's on once they approve and why
an item couldn't be checked, each database that isn't backed up, the onboarding it replaces, and the
client's answer, with the form to approve or refuse it while it has none. Which features are on, and
which databases aren't backed up, is worked out by the functions the member's record uses
(`onboarding_proposal`), so the client approves what comes in force.

Everything shown is built from the onboarding's stored content alone, as the read gives it, and its
fingerprint is the one the caller computed from that content. Each value that isn't fixed text is
escaped, as `pages` escapes it; a value that isn't text where text is expected is shown as JSON.
The labels and plain words are `page_text`'s.

An onboarding's link is `ONBOARDING_PATH` and the member's name, percent-escaped whole, as a work's
is; a name no link can hold is listed without one. The Warden's view shows the same content, with
no form (`onboarding_shown`).
"""

import json
from collections.abc import Callable, Mapping
from typing import Any, TypeGuard

from fastapi.responses import HTMLResponse

from sds.change_manager import page_text as text
from sds.change_manager.answer_form import CHOICE, FINGERPRINT, REASON
from sds.change_manager.caller import Choice, Onboarding
from sds.change_manager.pages import escaped, link_under, linked, page
from sds.change_manager.reading import ListedOnboarding
from sds.change_manager.sign_in_parts import HOME_PATH, ONBOARDING_PATH
from sds.instance.web.wire import FINGERPRINT_PREFIX
from sds.members_and_directives.onboarding_proposal import (
    COULDNT_CHECK,
    databases_not_ready,
    features_on,
    is_unchecked,
)


def onboarding_link(member: str) -> str | None:
    """The path of `member`'s onboarding page, or None for a name no link can hold."""
    return link_under(ONBOARDING_PATH, member)


def onboarding_answer_path(link: str) -> str:
    return f"{link}/answer"


def shown_onboarding_fingerprint(onboarding: Onboarding) -> str:
    """The onboarding's fingerprint as the read gave it, and as the form posts it."""
    return FINGERPRINT_PREFIX + onboarding.fingerprint.sha256


def onboardings_list(onboardings: tuple[ListedOnboarding, ...]) -> str:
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
    its content alone. A part the content doesn't say is left out."""
    content = onboarding.content
    creates = replaces = takes_over = ""
    if "creates" in content:
        said = _creates(content["creates"], content["footprint"])
        creates = f"<h3>{text.ONBOARDING_CREATES}</h3>{said}"
    if "replaces" in content:
        replaces = f"<p>{text.ONBOARDING_REPLACES} {_fingerprint(content['replaces'])}</p>"
    if "take_over" in content:
        takes_over = f"<h3>{text.TAKE_OVER}</h3>{_take_over(content)}"
    fingerprint = escaped(shown_onboarding_fingerprint(onboarding))
    return (
        f"<p>{text.FINGERPRINT}: <code>{fingerprint}</code></p>{replaces}"
        f"<h3>{text.ONBOARDING_FOOTPRINT}</h3>{_footprint(content['footprint'])}{creates}"
        f"{takes_over}"
        f"<h3>{text.ONBOARDING_MISSING}</h3>{_missing(content)}"
        f"<h3>{text.ONBOARDING_READINESS}</h3>"
        f"{_readiness(content)}{_not_backed_up(content)}"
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


def _item(onboarding: ListedOnboarding) -> str:
    name = linked(onboarding_link(onboarding.member), onboarding.member)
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


def _missing(content: Mapping[str, Any]) -> str:
    """What's missing, and for a takeover, what the ones that exist are."""
    missing = content["missing"]
    if not missing:
        return f"<p>{text.NOTHING_MISSING}</p>"
    items = "".join(
        f"<li>{_said(each['feature'])}: {_said(each['missing'])}. "
        f"{_said(text.ADDED_BY_TEXT.get(each['added_by'], each['added_by']))}</li>"
        for each in missing
    )
    taken = f"<p>{text.EXISTING_ARE_TAKEN_OVER}</p>" if "take_over" in content else ""
    return f"<ul>{items}</ul>{taken}"


def _readiness(content: Mapping[str, Any]) -> str:
    """Each feature's answer, whether it's on once the client approves, or once the app is taken
    over, and each thing that couldn't be read for it, and why."""
    readiness, unread = content["readiness"], content.get("unread", [])
    if not readiness:
        return f"<p>{text.NO_READINESS}</p>"
    footprint = {**content["footprint"], "databases": _databases(content)}
    on = [feature.value for feature in features_on({**content, "footprint": footprint})]
    comes_on = text.ON_ONCE_TAKEN_OVER if "take_over" in content else text.ON_ONCE_APPROVED
    items = "".join(
        f"<li>{_said(each['feature'])}: "
        f"{_said(text.READINESS_TEXT.get(each['answer'], each['answer']))}. "
        f"{comes_on if each['feature'] in on else text.OFF_ONCE_APPROVED}"
        f"{_why([item for item in unread if item['feature'] == each['feature']])}</li>"
        for each in readiness
    )
    return f"<ul>{items}</ul>"


def _not_backed_up(content: Mapping[str, Any]) -> str:
    """Each database SDS won't back up, by the landlord's name; nothing when there's none."""
    names = databases_not_ready(_databases(content), content["missing"])
    if not names:
        return ""
    takes_over = "take_over" in content
    said = text.NOT_BACKED_UP_ONCE_TAKEN_OVER if takes_over else text.NOT_BACKED_UP
    return f"<p>{said}: {_names(list(names))}.</p>"


def _databases(content: Mapping[str, Any]) -> list[str]:
    """The footprint's databases; none for a value that isn't names, which the page shows as it is
    in the footprint."""
    names = content["footprint"]["databases"]
    return names if _are_names(names) else []


def _why(unread: list[Mapping[str, Any]]) -> str:
    if not unread:
        return ""
    items = "".join(
        f"<li>{text.COULDNT_BE_READ} {_said(each['unread'])}: {_said(each['reason'])}"
        f"{'' if each['status'] is None else f' ({text.HTTP_STATUS} {_said(each["status"])})'}</li>"
        for each in unread
    )
    return f"<ul>{items}</ul>"


def _creates(creates: Mapping[str, Any], footprint: Mapping[str, Any]) -> str:
    """What's created once the client approves: the app, by the footprint's name for it, with its
    branch, port, and limits, and each database with its limits."""
    app, deploys = creates["app"], footprint["deploys"]
    items = []
    if app is not None:
        name = _said(deploys["app"] if isinstance(deploys, Mapping) else deploys)
        items.append(
            f"{text.APP} {name}, {text.FROM_THE_BRANCH} {_said(app['branch'])}, "
            f"{text.ON_PORT} {_said(app['port'])}, {_limits(app)}"
        )
    items += [f"{text.DATABASE} {_said(e['name'])}, {_limits(e)}" for e in creates["databases"]]
    if not items:
        return f"<p>{text.NOTHING_CREATED}</p>"
    return f"<ul>{''.join(f'<li>{item}</li>' for item in items)}</ul>"


def _take_over(content: Mapping[str, Any]) -> str:
    """What a takeover would take, in plain words. Each part that couldn't be checked says so, and
    why, in its place. Each database is shown by the footprint's name in the same place, which is
    the name it would have; a list with more or fewer names shows none."""
    given = content["take_over"]
    app, labels = given["app"], text.TAKE_OVER_LABELS
    databases, names = given["databases"], _databases(content)
    if len(names) != len(databases):
        names = [""] * len(databases)
    named = list(zip(names, databases, strict=True))
    rows = {
        labels["app"]: f"{_checked(app['name'], _said)} ({text.HOSTINGS_ID} {_said(app['uuid'])})",
        labels["source"]: _checked(given["source"], _source),
        labels["domains"]: _checked(given["domains"], _names),
        labels["settings"]: _checked(given["settings"], _names),
        labels["storage"]: _checked(given["storage"], lambda each: _listed(each, _storage)),
        labels["databases"]: _listed(named, lambda each: _taken_database(*each)),
        labels["other_database_hosts"]: _other_hosts(given),
        labels["list_fingerprint"]: _fingerprint(given["list_fingerprint"]),
    }
    shown = "".join(f"<dt>{label}</dt><dd>{said}</dd>" for label, said in rows.items())
    said = f"<p>{text.TAKE_OVER_SAID}</p><p>{text.STORAGE_NOT_BACKED_UP}</p>"
    return f"{said}<dl>{shown}</dl>"


def _checked(part: Any, show: Callable[[Any], str]) -> str:
    """The part as `show` gives it, or that it couldn't be checked, and why."""
    if is_unchecked(part):
        return f"{text.COULDNT_BE_CHECKED}: {_said(part[COULDNT_CHECK])}."
    return show(part)


def _listed[T](items: list[T], show: Callable[[T], str]) -> str:
    if not items:
        return text.NONE
    return f"<ul>{''.join(f'<li>{show(each)}</li>' for each in items)}</ul>"


def _source(source: Mapping[str, Any]) -> str:
    return f"{_said(source['repository'])}, {text.FROM_THE_BRANCH} {_said(source['branch'])}"


def _storage(storage: Mapping[str, Any]) -> str:
    kind = _said(text.STORAGE_TEXT.get(str(storage["kind"]), storage["kind"]))
    name = "" if storage["name"] == "" else f" {_said(storage['name'])}"
    at = storage["host_path"]
    on_the_server = "" if at is None else f", {text.ON_THE_SERVER_AT} {_said(at)}"
    return f"{kind}{name}, {text.SEEN_AT} {_said(storage['mount_path'])}{on_the_server}"


def _taken_database(name: str, database: Mapping[str, Any]) -> str:
    """The database, by the name it would have and its id, and whether its backup was restored in a
    test."""
    backup = database["backup"]
    answer, reason = backup["answer"], backup["reason"]
    said = _said(text.BACKUP_TEXT.get(str(answer), answer))
    why = "" if reason == "" else f" {_said(reason)}."
    return (
        f"{_said(name)} ({text.HOSTINGS_ID} {_said(database['uuid'])}): "
        f"{_said(database['engine'])}. {text.VERSION_OF_IT}: "
        f"{_checked(database['version'], lambda version: f'{_said(version)}.')} {said}{why}"
    )


def _other_hosts(given: Mapping[str, Any]) -> str:
    """The databases the settings point to that aren't taken over, and the settings that couldn't be
    checked for one: all of them, when the settings couldn't be read."""
    if is_unchecked(given["settings"]):
        return text.HOSTS_COULDNT_BE_CHECKED
    hosts, unread = given["other_database_hosts"], given["settings_whose_host_couldnt_be_checked"]
    said = _listed(
        hosts, lambda each: f"{_said(each['host'])}, {text.NAMED_BY} {_names(each['settings'])}"
    )
    if unread == []:
        return said
    # With none found, "None" would say that nothing points to one, which isn't known.
    return f"{said if hosts else ''}<p>{text.SETTINGS_UNCHECKED}: {_names(unread)}.</p>"


def _limits(given: Mapping[str, Any]) -> str:
    return (
        f"{text.WITH_AT_MOST} {_said(given['cpu_millicores'])} {text.CPU_MILLICORES} "
        f"{_said(given['memory_mib'])} {text.MEMORY_MIB}"
    )


def _yes_or_no(value: object) -> str:
    if value is True:
        return text.YES
    if value is False:
        return text.NO
    return _said(value)


def _names(names: object) -> str:
    if _are_names(names):
        return escaped(", ".join(names)) if names else text.NONE
    return _said(names)


def _are_names(given: object) -> TypeGuard[list[str]]:
    return isinstance(given, list) and all(type(name) is str for name in given)


def _fingerprint(value: object) -> str:
    """A fingerprint in the stored content, as the page shows the onboarding's own."""
    if type(value) is str:
        return f"<code>{escaped(FINGERPRINT_PREFIX + value)}</code>"
    return _said(value)


def _said(value: object) -> str:
    """Text, escaped; a whole number; any other value as JSON, escaped."""
    if type(value) is str:
        return escaped(value)
    if type(value) is int:
        return str(value)
    return f"<code>{escaped(json.dumps(value, ensure_ascii=False))}</code>"
