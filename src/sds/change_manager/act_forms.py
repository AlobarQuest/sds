"""The forms of the acts on a work: the client's cancel, and the Warden's close, retry, and lift.

Each act has a form of its own, shown only when the read says the person may do it now
(`sds.change_manager.reading.Place.may_do`), with a box the person ticks to confirm it. The box is
checked again when the form arrives (`is_confirmed`), since a browser needn't hold to `required`. A
form names the work, and the Warden's how many entries its record held too, in its address, and
holds nothing else.
"""

from dataclasses import dataclass
from typing import Final

from sds.change_manager import act_text as text
from sds.change_manager.answer_form import fields_of
from sds.instance.web.wire import CANCEL, CLOSE, LIFT, RETRY

CONFIRM: Final = "confirm"
CONFIRMED: Final = "yes"
FIELDS: Final = frozenset({CONFIRM})


@dataclass(frozen=True)
class ActForm:
    """What an act's form says: what the act does, its box, and its button."""

    act: str
    says: str
    confirms: str
    button: str

    def shown(self, action: str) -> str:
        """The form, posting to `action`, already escaped."""
        box = f"confirm-{self.act}"
        return (
            f'<form method="post" action="{action}"><p>{self.says}</p>'
            f'<input type="checkbox" id="{box}" name="{CONFIRM}" value="{CONFIRMED}" required>'
            f'<label for="{box}">{self.confirms}</label>'
            f'<button type="submit">{self.button}</button></form>'
        )


CANCEL_FORM: Final = ActForm(CANCEL, text.CANCEL_SAYS, text.CANCEL_CONFIRMS, text.CANCEL_BUTTON)
# The Warden's, in the order a page shows them.
WARDENS_FORMS: Final = (
    ActForm(RETRY, text.RETRY_SAYS, text.RETRY_CONFIRMS, text.RETRY_BUTTON),
    ActForm(LIFT, text.LIFT_SAYS, text.LIFT_CONFIRMS, text.LIFT_BUTTON),
    ActForm(CLOSE, text.CLOSE_SAYS, text.CLOSE_CONFIRMS, text.CLOSE_BUTTON),
)


def is_confirmed(body: bytes) -> bool:
    """Whether the body is an act's form, with its box ticked."""
    return fields_of(body, FIELDS) == {CONFIRM: CONFIRMED}
