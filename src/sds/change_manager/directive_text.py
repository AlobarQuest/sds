"""The fixed text of the directives and version limits, on the client's page and the Warden's,
beside `page_text`, the home of the rest.

- `DIRECTIVE_TEXT`: each kind of change a directive can be in force for, in plain words, by its
  name. One the map doesn't hold is shown by its name.
- `HOUSE_RULE_OFF_TEXT`: what it means that a house rule is switched off, by its number.
- `REFUSED`: why the instance refused a change, for each of Intake's `Refusal` members, built by
  going through them all, so no new member falls through.
"""

from types import MappingProxyType
from typing import Final

from sds.change_manager.page_text import REFUSED_OTHERWISE
from sds.intake.answers import Refusal
from sds.members_and_directives.kinds_of_change import (
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)

HEADING: Final = "Directives and version limits"
WHAT_A_DIRECTIVE_APPROVES: Final = (
    "A directive is a decision you make once: it approves a kind of change in advance. While it's"
    " on for a member, SDS makes each change of that kind without asking you first, once it passes"
    " the member's checks. Work you ask for yourself still waits for your answer."
)
WHAT_TURNING_OFF_LEAVES: Final = (
    "Turning a directive off doesn't undo what's already approved: a change it approved before then"
    " goes on. From then on, SDS asks you."
)
WHAT_A_LIMIT_STOPS: Final = (
    "A dependency is a piece of outside code that an app uses. A version limit keeps one"
    " dependency of a member below the version you choose: SDS proposes no"
    " routine update to that version or a later one. A security patch still applies, even past a"
    " version limit, and SDS tells you when it goes past yours."
)
NO_MEMBERS: Final = "No member is onboarded yet, so there's nothing to set."

DIRECTIVES: Final = "Directives"
DIRECTIVE_TEXT: Final = MappingProxyType(
    {
        WITHIN_ITS_MAJOR_VERSION.name: (
            "Dependency updates within a major version, such as from 2.3.1 to 2.4.0 and never to"
            " 3.0.0. This includes updates of a dependency below 1.0, such as from 0.2 to 0.3,"
            " which may change how it behaves"
        ),
        TO_A_NEW_MAJOR_VERSION.name: (
            "Dependency updates to a new major version, such as from 2.3.1 to 3.0.0, which may"
            " change how it behaves"
        ),
    }
)
ON: Final = "On"
OFF: Final = "Off"
TURN_ON: Final = "Turn it on"
TURN_OFF: Final = "Turn it off"
NOT_ON_OFFER: Final = "SDS no longer offers this one. Once it's off, you can't turn it on again."

VERSION_LIMITS: Final = "Version limits"
NO_LIMITS: Final = "No version limit has been set."
STAYS_BELOW: Final = "stays below"
NO_LIMIT_NOW: Final = "has no version limit now. The one it had was removed"
NEW_LIMIT: Final = "Set a version limit for another dependency"
DEPENDENCY: Final = "Dependency, by its name in npm"
BELOW: Final = "Stay below this version, such as 6.0.0"
SET_LIMIT: Final = "Set the limit"
REMOVE_LIMIT: Final = "Remove the limit"
TIMES_CHANGED: Final = "Times changed:"

HOUSE_RULES: Final = "House rules"
HOUSE_RULE_OFF_TEXT: Final = MappingProxyType(
    {
        4: (
            "App Wardens switched off house rule 4 for this member: SDS doesn't restart its app"
            " when it's down. It still reports it."
        ),
        5: "App Wardens switched off house rule 5 for this member: SDS doesn't back it up nightly.",
    }
)
HOUSE_RULE_OFF: Final = "App Wardens switched off this house rule for this member:"
NO_HOUSE_RULE_OFF: Final = "None is switched off in this member's record."
OFF_BY_A_SETTING: Final = (
    "App Wardens can also turn house rule 4 or 5 off for a member in the settings of the client's"
    " instance, which this page doesn't show."
)

MEMBER_UNREAD: Final = (
    "This member's directives, version limits, and house rules couldn't be checked. Try again in a"
    " few minutes."
)
COULDNT_READ: Final = (
    "The directives, version limits, and house rules couldn't be checked. Try again in a few"
    " minutes."
)
CANT_TELL: Final = (
    "SDS couldn't tell whether your change was recorded. Open the directives and version limits"
    " again to see what's set now."
)
NO_SUCH_MEMBER: Final = "That member isn't one of yours, so nothing was recorded."
BACK: Final = "Back to the directives and version limits"

WARDENS_SAYS: Final = (
    "What the client has set for each member. Only the client sets, changes, or removes a directive"
    " or a version limit."
)

ALREADY_LISTED: Final = (
    "This dependency already has a version limit on the page, or had one, so nothing was recorded."
    " Look at the page again, see what's set now, and change it there."
)
_REFUSED_TEXT: Final = {
    Refusal.CHANGED_SINCE: (
        "This was changed after you opened the page, so nothing was recorded. Look at the page"
        " again, see what's set now, and choose again."
    ),
    Refusal.NOT_ON_OFFER: "SDS doesn't offer a directive for that, so nothing was recorded.",
    Refusal.NOT_A_DEPENDENCY: (
        "That isn't a dependency's name as npm writes one, so nothing was recorded."
    ),
    Refusal.NOT_A_RELEASE_VERSION: (
        "The version to stay below has to be three numbers, such as 6.0.0, so nothing was recorded."
    ),
    Refusal.NOT_A_MEMBER: NO_SUCH_MEMBER,
    Refusal.A_SECRET: "What you wrote has the shape of a secret, so nothing was recorded.",
    Refusal.CANT_BE_KEPT: (
        "What you wrote holds something the record can't keep, so nothing was recorded."
    ),
    Refusal.NOT_AN_ANSWER: "That wasn't a whole change, so nothing was recorded.",
}
REFUSED: Final = MappingProxyType(
    {refusal: _REFUSED_TEXT.get(refusal, REFUSED_OTHERWISE) for refusal in Refusal}
)
