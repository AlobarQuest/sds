"""The page of each member's directives, version limits, and house rules: for the client with the
forms that change the first two, and for the Warden with none of those, and the form that switches
each house rule (`house_rule_pages`; rules 7, 8, 23, and 30).

One page has a section for each onboarded member. It shows each directive the read gives, on or off;
each version limit, a removed one too; how many times each was changed; and, on the client's page,
each house rule App Wardens switched off, without its reason. A member the instance couldn't read
says so, and shows nothing as set or unset.

On the client's page, a directive that's on has the form to turn it off, and one that's off and on
offer the form to turn it on. A version limit has a form to set its version, and, while it's set,
one to remove it. A last form sets one for another dependency. Each form posts to `CHANGE_PATH` the
member, the directive or the version limit, `set` or `remove`, the version to stay below when a
limit is set, and how many changes the page showed that it had had, under the names the instance's
path takes them by (`sds.instance.web.wire`).

`posted_change` reads the form back with `answer_form.fields_of`, the strict reader Change Manager's
forms share: exactly one of the forms' fields, and a count written as the page writes it. What the
client typed loses the spaces around it. Whether the change may be made is the instance's to judge.

Each value that isn't fixed text is escaped (`shown.escaped`); the text is `directive_text`'s.
"""

from collections.abc import Callable
from typing import Final

from fastapi.responses import Response

from sds.change_manager import directive_text as text
from sds.change_manager import page_text
from sds.change_manager.answer_form import fields_of
from sds.change_manager.caller import PartChange
from sds.change_manager.pages import page
from sds.change_manager.parts_reading import DirectiveInForce, LimitInForce, MemberParts, Parts
from sds.change_manager.shown import escaped
from sds.change_manager.sign_in_parts import DIRECTIVES_PATH, HOME_PATH
from sds.instance.web.wire import (
    ANSWER,
    BELOW,
    CHANGES,
    DIRECTIVE,
    DIRECTIVE_FIELDS,
    MEMBER,
    MOST_CHANGES,
    REMOVE,
    SET,
    VERSION_LIMIT,
    VERSION_LIMIT_FIELDS,
)

CHANGE_PATH: Final = f"{DIRECTIVES_PATH}/change"
# Shows a member's house rules, already escaped, from its place on the page, its name, and its
# parts.
type RulesShown = Callable[[str, str, Parts], str]


def posted_change(body: bytes) -> PartChange | None:
    """The change the body gives, or None for one that isn't one of the forms."""
    given = fields_of(body, DIRECTIVE_FIELDS | VERSION_LIMIT_FIELDS)
    if given is None or given.get(ANSWER) not in {SET, REMOVE}:
        return None
    sets, count = given[ANSWER] == SET, count_in(given.get(CHANGES, ""))
    part, fields = (
        (DIRECTIVE, DIRECTIVE_FIELDS)
        if DIRECTIVE in given
        else (VERSION_LIMIT, VERSION_LIMIT_FIELDS)
    )
    if not sets:
        fields = fields - {BELOW}
    if given.keys() != fields or count is None:
        return None
    below = given.get(BELOW)
    return PartChange(
        member=given[MEMBER],
        part=part,
        name=given[part].strip(),
        sets=sets,
        below=None if below is None else below.strip(),
        changes=count,
    )


def count_in(given: str) -> int | None:
    """A count of changes, written as the page writes it."""
    if not (given.isascii() and given.isdigit()) or len(given) > len(str(MOST_CHANGES)):
        return None
    count = int(given)
    return count if str(count) == given and count < MOST_CHANGES else None


def directives_link(path: str = DIRECTIVES_PATH) -> str:
    """The home page's link to the page at `path`, already escaped."""
    return f'<p><a href="{path}">{text.HEADING}</a></p>'


def directives_page(members: tuple[MemberParts, ...]) -> Response:
    """The client's page, with the forms."""
    said = (text.WHAT_A_DIRECTIVE_APPROVES, text.WHAT_TURNING_OFF_LEAVES, text.WHAT_A_LIMIT_STOPS)
    shown = members_shown(members, forms=True, rules=_rules_off)
    by_a_setting = f"<p>{text.OFF_BY_A_SETTING}</p>" if members else ""
    body = (
        f"{''.join(f'<p>{each}</p>' for each in said)}{shown}{by_a_setting}"
        f'<p><a href="{HOME_PATH}">{page_text.BACK}</a></p>'
    )
    return page(200, text.HEADING, body, signed_in=True)


def directives_message(status: int, said: str) -> Response:
    """A page that says `said`, fixed text, with a link to the client's page."""
    link = f'<a href="{DIRECTIVES_PATH}">{text.BACK}</a>'
    return page(status, text.HEADING, f"<p>{escaped(said)}</p><p>{link}</p>", signed_in=True)


def members_shown(members: tuple[MemberParts, ...], *, forms: bool, rules: RulesShown) -> str:
    """Each member's section, with the client's `forms` or none, and its house rules as `rules`
    shows them, already escaped."""
    if not members:
        return f"<p>{text.NO_MEMBERS}</p>"
    return "".join(_member(place, each, forms, rules) for place, each in enumerate(members))


def _member(place: int, member: MemberParts, forms: bool, rules: RulesShown) -> str:
    """`place` is the member's on the page, which keeps each box's id its own."""
    if member.parts is None:
        said = f"<p>{text.MEMBER_UNREAD}</p>"
    else:
        said = _parts(place, member.member, member.parts, forms)
        said += f"<h3>{text.HOUSE_RULES}</h3>{rules(str(place), member.member, member.parts)}"
    return f"<section><h2>{escaped(member.member)}</h2>{said}</section>"


def _parts(place: int, member: str, parts: Parts, forms: bool) -> str:
    directives = "".join(
        f"<li>{_directive_said(each)}{_directive_form(member, each) if forms else ''}</li>"
        for each in parts.directives
    )
    limits = "".join(
        f"<li>{_limit_said(each)}"
        f"{_limit_forms(f'{place}-{number}', member, each) if forms else ''}</li>"
        for number, each in enumerate(parts.version_limits)
    )
    return (
        f"<h3>{text.DIRECTIVES}</h3><ul>{directives}</ul>"
        f"<h3>{text.VERSION_LIMITS}</h3>"
        f"{f'<ul>{limits}</ul>' if limits else f'<p>{text.NO_LIMITS}</p>'}"
        f"{_new_limit_form(str(place), member) if forms else ''}"
    )


def _rules_off(_place: str, _member: str, parts: Parts) -> str:
    """The house rules App Wardens switched off, as the client is shown them."""
    rules = "".join(f"<li>{_rule_said(rule)}</li>" for rule in parts.house_rules_off)
    return f"<ul>{rules}</ul>" if rules else f"<p>{text.NO_HOUSE_RULE_OFF}</p>"


def _directive_said(directive: DirectiveInForce) -> str:
    named = text.DIRECTIVE_TEXT.get(directive.directive, directive.directive)
    state = text.ON if directive.on else text.OFF
    return f"{escaped(named)}: {state}. {times_changed(directive.changes)}"


def _limit_said(limit: LimitInForce) -> str:
    said = (
        text.NO_LIMIT_NOW if limit.below is None else f"{text.STAYS_BELOW} {escaped(limit.below)}"
    )
    return f"<code>{escaped(limit.version_limit)}</code> {said}. {times_changed(limit.changes)}"


def times_changed(changes: int) -> str:
    return f"{text.TIMES_CHANGED} {changes}."


def _rule_said(rule: int) -> str:
    return text.HOUSE_RULE_OFF_TEXT.get(rule, f"{text.HOUSE_RULE_OFF} {rule}.")


def _directive_form(member: str, directive: DirectiveInForce) -> str:
    """The form that turns it off while it's on, or on while it's on offer."""
    if not directive.on and not directive.on_offer:
        return ""
    hidden = {
        MEMBER: member,
        DIRECTIVE: directive.directive,
        ANSWER: REMOVE if directive.on else SET,
        CHANGES: str(directive.changes),
    }
    warned = "" if directive.on_offer else f"<p>{text.NOT_ON_OFFER}</p>"
    return warned + form_to(
        CHANGE_PATH, hidden, "", text.TURN_OFF if directive.on else text.TURN_ON
    )


def _limit_forms(place: str, member: str, limit: LimitInForce) -> str:
    """The form that sets its version, and, while it's set, the one that removes it."""
    named = {MEMBER: member, VERSION_LIMIT: limit.version_limit, CHANGES: str(limit.changes)}
    sets = form_to(
        CHANGE_PATH, named | {ANSWER: SET}, text_box(BELOW, text.BELOW, place), text.SET_LIMIT
    )
    if limit.below is None:
        return sets
    return sets + form_to(CHANGE_PATH, named | {ANSWER: REMOVE}, "", text.REMOVE_LIMIT)


def _new_limit_form(place: str, member: str) -> str:
    boxes = text_box(VERSION_LIMIT, text.DEPENDENCY, place) + text_box(BELOW, text.BELOW, place)
    hidden = {MEMBER: member, ANSWER: SET, CHANGES: "0"}
    return f"<h4>{text.NEW_LIMIT}</h4>{form_to(CHANGE_PATH, hidden, boxes, text.SET_LIMIT)}"


def text_box(name: str, label: str, place: str) -> str:
    box = f"{name}-{place}"
    return (
        f'<label for="{box}">{label}</label><input type="text" id="{box}" name="{name}" required>'
    )


def form_to(action: str, hidden: dict[str, str], boxes: str, button: str) -> str:
    """A form that posts `hidden` and what's typed in `boxes` to `action`, already escaped."""
    fields = "".join(
        f'<input type="hidden" name="{name}" value="{escaped(value)}">'
        for name, value in hidden.items()
    )
    return (
        f'<form method="post" action="{action}">{fields}{boxes}'
        f'<button type="submit">{button}</button></form>'
    )
