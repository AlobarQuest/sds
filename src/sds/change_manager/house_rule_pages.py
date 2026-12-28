"""Each member's house rules on the Warden's page of directives and version limits, with the form
that switches each one off or on again (rules 7, 8, 23, and 30).

For each house rule that can be switched, the page shows whether it's on in the member's record, how
many times it was switched, and the last switch's time and reason; then what the form does, and the
form, with a box for the reason. It posts to `SWITCH_PATH` the member, the rule's number, `on` or
`off`, the reason, and how many switches the page showed, under the names the instance's path takes
them by (`sds.instance.web.wire`).

`posted_switch` reads the form back with `answer_form.fields_of`: exactly the form's fields, and
numbers written as the page writes them. The reason loses the spaces around it. Whether the switch
may be made is the instance's to judge. Each value that isn't fixed text is escaped; the text is
`house_rule_text`'s.
"""

from typing import Final

from sds.change_manager import house_rule_text as text
from sds.change_manager.answer_form import fields_of
from sds.change_manager.caller import HouseRuleSwitch
from sds.change_manager.directive_pages import count_in, form_to, text_box, times_changed
from sds.change_manager.parts_reading import HouseRuleInForce, Parts
from sds.change_manager.shown import escaped
from sds.change_manager.sign_in_parts import DIRECTIVES_PATH, WARDENS_PATH
from sds.instance.web.wire import CHANGES, HOUSE_RULE, MEMBER, ON, REASON, SWITCH_FIELDS

WARDENS_DIRECTIVES_PATH: Final = f"{WARDENS_PATH}{DIRECTIVES_PATH}"
SWITCH_PATH: Final = f"{WARDENS_DIRECTIVES_PATH}/switch"
# `ON`'s two values on the form.
IS_ON: Final = "on"
IS_OFF: Final = "off"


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


def switches_shown(place: str, member: str, parts: Parts) -> str:
    """The member's house rules, each with its form, already escaped. `place` is the member's on the
    page, which keeps each box's id its own."""
    rules = "".join(
        f"<li>{_said(each)}{_switch_form(f'{place}-{each.house_rule}', member, each)}</li>"
        for each in parts.house_rules
    )
    return f"<ul>{rules}</ul>"


def _said(rule: HouseRuleInForce) -> str:
    state = text.ON if rule.on else text.OFF
    said = f"{text.RULE_TEXT[rule.house_rule]}: {state}. {times_changed(rule.changes)}"
    if rule.at is None or rule.reason is None:
        return said
    return f"{said} {text.LAST_SWITCHED} {escaped(rule.at)}. {text.BECAUSE} {escaped(rule.reason)}"


def _switch_form(place: str, member: str, rule: HouseRuleInForce) -> str:
    """The form that switches it off while it's on, and on while it's off."""
    says = text.SWITCH_OFF_SAYS if rule.on else text.SWITCH_ON_SAYS
    hidden = {
        MEMBER: member,
        HOUSE_RULE: str(rule.house_rule),
        ON: IS_OFF if rule.on else IS_ON,
        CHANGES: str(rule.changes),
    }
    button = text.SWITCH_OFF if rule.on else text.SWITCH_ON
    box = text_box(REASON, text.REASON, place)
    return f"<p>{says[rule.house_rule]}</p>{form_to(SWITCH_PATH, hidden, box, button)}"
