"""The model station's one contract: send a conversation to a model, and get its reply and what it
cost (D-170).

A conversation is fixed system text and its turns, in order, each SDS's or the model's. An adapter
sends it whole each time, so it keeps nothing between sends. Its answer is the reply's text and its
cost, or couldn't check, with a reason in fixed words that never repeats what the vendor or the
model sent (rule 23). The cost is a whole number, counted as the adapter counts it: US cents on a
client's own key, tokens on the Warden's subscription. Couldn't check still gives the cost of
whatever the vendor counted, so the budget counts every send (rule 37).

The two adapters are `anthropic_api.AnthropicApi` and `claude_subscription.ClaudeSubscription`. Each
holds the credential it sends with, read at each send, and nothing else ever does (rule 13).
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import NoReturn, Protocol


class Speaker(Enum):
    SDS = "user"
    MODEL = "assistant"


@dataclass(frozen=True)
class Turn:
    speaker: Speaker
    text: str


@dataclass(frozen=True)
class Conversation:
    system: str
    turns: tuple[Turn, ...]

    def __post_init__(self) -> None:
        if not self.turns or self.turns[0].speaker is not Speaker.SDS:
            raise ValueError("a conversation starts with SDS's turn")
        if self.turns[-1].speaker is not Speaker.SDS:
            raise ValueError("a conversation is sent when SDS has had the last turn")

    def then(self, *turns: Turn) -> "Conversation":
        return Conversation(self.system, (*self.turns, *turns))


class Said(Enum):
    REPLIED = "replied"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a send has two answers; compare it with `is`")


@dataclass(frozen=True)
class ModelAnswer:
    """Replied gives the reply's text; couldn't check gives a reason. Both give the cost. The text
    is left out of the `repr`, since a model wrote it."""

    answer: Said
    cost: int
    text: str = field(default="", repr=False)
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Said) or type(self.cost) is not int or self.cost < 0:
            raise ValueError("an answer is a `Said`, with a cost that's a whole number from 0")
        if (self.answer is Said.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; replied gives none")
        if self.answer is Said.COULDNT_CHECK and self.text:
            raise ValueError("couldn't check gives no text")

    def __bool__(self) -> NoReturn:
        raise TypeError("a send has two answers; compare its `answer` with `is`")


def couldnt(reason: str, cost: int = 0) -> ModelAnswer:
    return ModelAnswer(Said.COULDNT_CHECK, cost, reason=reason)


class TalksToAModel(Protocol):
    def send(self, conversation: Conversation, /) -> ModelAnswer:
        """Send the whole conversation once, and give the model's reply. Raises nothing for the
        vendor being down: that's couldn't check."""
        ...


def whole_number(value: object) -> int | None:
    """`value` when it's a whole number from 0, as a vendor's usage counts tokens; otherwise
    None."""
    return value if type(value) is int and value >= 0 else None
