"""A send's answer: sent, refused, or couldn't send (build quality 2).

A check's `Answer` from `sds.checks.result` is passed, failed, or couldn't check, which a send
isn't: alert-hub refusing an alert isn't a failed check, and the sender checks nothing about the
world. So a send has its own three answers, with couldn't send never read as sent.
"""

from dataclasses import dataclass
from enum import Enum
from typing import NoReturn


class Send(Enum):
    SENT = "sent"
    REFUSED = "refused"
    COULDNT_SEND = "couldn't send"

    def __bool__(self) -> NoReturn:
        raise TypeError("a send has three answers; compare it with `is`")


@dataclass(frozen=True)
class SendAnswer:
    """What one send came to. Only sent gives alert-hub's outcome, and the alert's id where
    alert-hub gives one; refused and couldn't send give a reason."""

    answer: Send
    outcome: str | None = None
    alert_id: str | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Send):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        if not isinstance(self.reason, str):
            raise ValueError("an answer's reason is text")
        sent = self.answer is Send.SENT
        if (self.outcome is not None) is not sent:
            raise ValueError("only sent gives an outcome, and it always does")
        if self.alert_id is not None and not sent:
            raise ValueError("only sent gives an alert's id")
        if sent is bool(self.reason.strip()):
            raise ValueError("refused and couldn't send give a reason; sent gives none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a send has three answers; compare its `answer` with `is`")
