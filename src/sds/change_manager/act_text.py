"""The fixed text of the acts on a work, for the client's cancel and the Warden's close, retry, and
lift, beside `page_text`, the home of the rest."""

from types import MappingProxyType
from typing import Final

from sds.change_manager import page_text
from sds.intake.answers import Refusal

NOT_CONFIRMED: Final = "Tick the box to confirm, then send it again. Nothing was sent."
NOTHING_SENT: Final = "The work couldn't be read, so nothing was sent. Try again in a few minutes."
# Why nothing was sent, when the instance refused to read the work again before the act.
LOGIN_ENDED: Final = f"{page_text.WARDENS_LOGIN_ENDED} So nothing was sent."
NO_SUCH_WORK: Final = "The client has no such work, so nothing was sent."
READ_REFUSED: Final = "The instance refused to read the work, so nothing was sent."
COULDNT_CHECK: Final = (
    "SDS couldn't tell whether this was recorded. Open the work to see where it stands."
)

CANCEL_HEADING: Final = "Cancel this work"
CANCEL_SAYS: Final = (
    "The work ends, and SDS releases nothing for it after that. You can cancel until its release"
    " starts. To try again, send a new request."
)
CANCEL_CONFIRMS: Final = "Yes, cancel this work"
CANCEL_BUTTON: Final = "Cancel the work"

WARDENS_ACTS: Final = "What you can do"
CLOSE_SAYS: Final = (
    "Close it: the work ends, and no release of it starts after that. Held work ends once you lift"
    " its hold."
)
# Of work already closed or cancelled, which only its stop or its time limit holds.
CLOSE_ENDED_SAYS: Final = (
    "Close it for good: the work, already closed or cancelled, ends where it stands, and SDS does"
    " no more for it, such as deleting its branches or finishing a rollback. The record then names"
    " each branch SDS left or may have left. A hold on its change stays until you lift it."
)
CLOSE_CONFIRMS: Final = "Yes, close this work"
CLOSE_BUTTON: Final = "Close the work"
RETRY_SAYS: Final = "Retry it: SDS tries the step again where the work stands."
# Of work already closed or cancelled that stopped before Watch and report.
RETRY_ENDED_SAYS: Final = (
    "Retry it: SDS lifts the stop, and the work, already closed or cancelled, goes on to Watch and"
    " report. The step where it stopped doesn't run again."
)
RETRY_CONFIRMS: Final = "Yes, retry this work"
RETRY_BUTTON: Final = "Retry the work"
LIFT_SAYS: Final = (
    "Lift the hold: SDS may try this change again. If the work is already closed or cancelled, it"
    " ends instead."
)
LIFT_CONFIRMS: Final = "Yes, lift the hold"
LIFT_BUTTON: Final = "Lift the hold"

# Why the instance refused an act: the work moved on, or someone acted first.
CANT_ACT: Final = MappingProxyType(
    {
        Refusal.CANT_CANCEL: "This work can't be cancelled now. Open it again to see why.",
        Refusal.CANT_CLOSE: "This work can't be closed now. Open it again to see why.",
        Refusal.CANT_RETRY: "This work can't be retried now. Open it again to see why.",
        Refusal.CANT_LIFT: "This work has no hold to lift now. Open it again to see why.",
    }
)
