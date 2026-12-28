"""Each member's house rules on the Warden's page of directives and version limits, with the form
that switches each one off or on again (rules 7, 8, 23, and 30).

For each house rule that can be switched, the page shows whether it's on in the member's record, how
many times it was switched, and the last switch's time and reason; then what the form does, and the
form, with a box for the reason. It posts to `SWITCH_PATH` the member, the rule's number, `on` or
`off`, the reason, and how many switches the page showed, under the names the instance's path takes
them by (`sds.instance.web.wire`).

`posted_switch` reads the form back with `answer_form.fields_of`: exactly the form's fields, and
numbers written as the page writes them. The reason loses the spaces around it. Whether the switch
may be made is the instance's to judge. `switch_typed`, `switch_again`, and `switch_boxes` keep the
reason for a page that says the form wasn't taken, and put it back in the rule's box, as
`directive_pages` does a version limit's (`typed_text`). Each value that isn't fixed text is
escaped; the text is `house_rule_text`'s.
"""

from dataclasses import dataclass, field
from typing import Final

from sds.change_manager import house_rule_text as text
from sds.change_manager.answer_form import fields_of
from sds.change_manager.caller import HouseRuleSwitch
from sds.change_manager.directive_pages import (
    box_id,
    count_in,
    form_to,
    place_of,
    text_box,
    times_changed,
)
from sds.change_manager.page_text import WHAT_YOU_TYPED
from sds.change_manager.parts_reading import HouseRuleInForce, MemberParts, Parts
from sds.change_manager.shown import escaped
from sds.change_manager.sign_in_parts import WARDENS_DIRECTIVES_PATH
from sds.change_manager.typed_text import AGAIN, Boxes, Typed, TypedBox
from sds.instance.web.wire import CHANGES, HOUSE_RULE, MEMBER, ON, REASON, SWITCH_FIELDS

SWITCH_PATH: Final = f"{WARDENS_DIRECTIVES_PATH}/switch"
# `ON`'s two values on the form.
IS_ON: Final = "on"
IS_OFF: Final = "off"
SWITCH_AGAIN_FIELDS: Final = frozenset({MEMBER, HOUSE_RULE, REASON})


@dataclass(frozen=True)
class SwitchTyped:
    """The reason typed in the form of a member's house rule, by its number as posted."""

    member: str
    house_rule: str
    reason: str = field(repr=False)


def posted_switch(body: bytes) -> HouseRuleSwitch | None:
    """The switch the body gives, or None for one that isn't the form."""
    given = fields_of(body, SWITCH_FIELDS)
    if given is None or given.keys() != SWITCH_FIELDS or given[ON] not in {IS_ON, IS_OFF}:
        return None
    rule, count = count_in(given[HOUSE_RULE]), count_in(given[CHANGES])
    if rule is None or count is None:
        return None
    return HouseRuleSwitch(
        member=given[MEMBER],
        house_rule=rule,
        on=given[ON] == IS_ON,
        reason=given[REASON].strip(),
        changes=count,
    )


def switch_again(body: bytes) -> SwitchTyped | None:
    """What the body gives back of a switch's form, or None for another body."""
    given = fields_of(body, SWITCH_AGAIN_FIELDS)
    if given is None or given.keys() != SWITCH_AGAIN_FIELDS:
        return None
    return SwitchTyped(given[MEMBER], given[HOUSE_RULE], given[REASON])


def switch_typed(body: bytes) -> Typed | None:
    """The reason in the body of a switch's form, or of the form back to it; None for another body,
    or one with no reason."""
    given = fields_of(body, SWITCH_FIELDS)
    if given is None or not given.keys() >= SWITCH_AGAIN_FIELDS or not given[REASON].strip():
        return None
    names = {MEMBER: given[MEMBER], HOUSE_RULE: given[HOUSE_RULE]}
    return Typed(SWITCH_PATH + AGAIN, names, (TypedBox(REASON, WHAT_YOU_TYPED, given[REASON]),))


def switch_boxes(members: tuple[MemberParts, ...], typed: SwitchTyped) -> Boxes:
    """`typed`, by the id of the rule's box on the page of `members`. For a member or a rule the
    page doesn't show, it's an id it doesn't have."""
    place = f"{place_of(members, typed.member)}-{typed.house_rule}"
    return {box_id(REASON, place): typed.reason}


def switches_shown(place: str, member: str, parts: Parts, boxes: Boxes) -> str:
    """The member's house rules, each with its form, already escaped. `place` is the member's on the
    page, which keeps each box's id its own, and `boxes` what was typed."""
    rules = "".join(
        f"<li>{_said(each)}{_switch_form(f'{place}-{each.house_rule}', member, each, boxes)}</li>"
        for each in parts.house_rules
    )
    return f"<ul>{rules}</ul>"


def _said(rule: HouseRuleInForce) -> str:
    state = text.ON if rule.on else text.OFF
    said = f"{text.RULE_TEXT[rule.house_rule]}: {state}. {times_changed(rule.changes)}"
    if rule.at is None or rule.reason is None:
        return said
    return f"{said} {text.LAST_SWITCHED} {escaped(rule.at)}. {text.BECAUSE} {escaped(rule.reason)}"


def _switch_form(place: str, member: str, rule: HouseRuleInForce, boxes: Boxes) -> str:
    """The form that switches it off while it's on, and on while it's off."""
    says = text.SWITCH_OFF_SAYS if rule.on else text.SWITCH_ON_SAYS
    hidden = {
        MEMBER: member,
        HOUSE_RULE: str(rule.house_rule),
        ON: IS_OFF if rule.on else IS_ON,
        CHANGES: str(rule.changes),
    }
    button = text.SWITCH_OFF if rule.on else text.SWITCH_ON
    box = text_box(REASON, text.REASON, place, boxes)
    return f"<p>{says[rule.house_rule]}</p>{form_to(SWITCH_PATH, hidden, box, button)}"
