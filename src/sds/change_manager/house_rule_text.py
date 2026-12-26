"""The fixed text of the Warden's switch of a house rule, beside `directive_text`, which holds the
rest of its page's.

- `RULE_TEXT`: each house rule that can be switched, in plain words, by its number.
- `SWITCH_OFF_SAYS` and `SWITCH_ON_SAYS`: what switching it off stops, and what switching it on
  again starts.
- `REFUSED`: why the instance refused a switch, for each of Intake's `Refusal` members, built by
  going through them all, so no new member falls through.
"""

from types import MappingProxyType
from typing import Final

from sds.change_manager.page_text import REFUSED_OTHERWISE
from sds.instance.web.wire import MOST_REASON_BYTES
from sds.intake.answers import Refusal

WARDENS_SAYS: Final = (
    "You can switch house rule 4 or 5 off, or on again, for one member, with a reason that only the"
    " Warden is shown. The client is shown that a rule is off. A setting of the client's instance"
    " can also keep either rule off: this switch doesn't change it, and this page doesn't show it."
)
RULE_TEXT: Final = MappingProxyType(
    {
        4: "House rule 4, SDS restarts the member's app when it's down by accident",
        5: "House rule 5, SDS backs the member up at least nightly",
    }
)
ON: Final = "On"
OFF: Final = "Off"
LAST_SWITCHED: Final = "Last switched at"
BECAUSE: Final = "Reason:"
SWITCH_OFF_SAYS: Final = MappingProxyType(
    {
        4: "Switched off, SDS no longer restarts this member's app. It still reports it down.",
        5: "Switched off, SDS makes no nightly backup of this member.",
    }
)
SWITCH_ON_SAYS: Final = MappingProxyType(
    {
        4: "Switched on, SDS restarts this member's app at its next look, if it's down.",
        5: "Switched on, SDS backs this member up within about an hour, and then nightly.",
    }
)
REASON: Final = "Reason"
SWITCH_OFF: Final = "Switch it off"
SWITCH_ON: Final = "Switch it on"
CANT_TELL: Final = (
    "SDS couldn't tell whether the switch was recorded. Open the directives and version limits"
    " again to see what's in force now."
)
_REFUSED_TEXT: Final = {
    Refusal.CHANGED_SINCE: (
        "This house rule was switched after you opened the page, so nothing was recorded. Look at"
        " the page again, see what's in force now, and choose again."
    ),
    Refusal.ALREADY_SWITCHED: (
        "This house rule is already switched that way for this member, so nothing was recorded."
    ),
    Refusal.NOT_A_MEMBER: "The client has no such member, so nothing was recorded.",
    Refusal.A_SECRET: "What you wrote has the shape of a secret, so nothing was recorded.",
    Refusal.CANT_BE_KEPT: (
        f"What you wrote is over {MOST_REASON_BYTES} bytes, or holds something the record can't"
        " keep, so nothing was recorded."
    ),
    Refusal.NOT_AN_ANSWER: (
        "That wasn't a whole switch of house rule 4 or 5, with its reason, so nothing was recorded."
    ),
}
REFUSED: Final = MappingProxyType(
    {refusal: _REFUSED_TEXT.get(refusal, REFUSED_OTHERWISE) for refusal in Refusal}
)
