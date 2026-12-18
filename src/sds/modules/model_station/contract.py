"""The model station's one contract: send a conversation to a model, and get its reply and what it
cost (D-170).

A conversation is fixed system text and its turns, in order, each SDS's or the model's. An adapter
sends it whole each time, so it keeps nothing between sends. Its answer is the reply's text and its
cost, or couldn't check, with a reason in fixed words that never repeats what the vendor or the
model sent (rule 23). The cost is a whole number, counted as the adapter counts it: US cents on a
client's own key, tokens on the Warden's subscription. Couldn't check still gives the cost of
whatever the vendor counted, so the budget counts every send (rule 37). A reply whose usage can't
be read is couldn't check with `cost_unread`, and a cost of 0: the vendor may have counted
anything, so whoever holds a budget counts the most the send was allowed.

A send may be given `most_cost`, the most it may cost. The adapter caps the reply's tokens so the
conversation, counted at its most (`most_input_tokens`), and the reply together cost no more; when
not even one reply token fits, it sends nothing and answers couldn't check (`NO_COST_LEFT`), at no
cost. So no send passes the budget's cost (rule 37).

The two adapters are `anthropic_api.AnthropicApi` and `claude_subscription.ClaudeSubscription`. Each
holds the credential it sends with, read at each send, and nothing else ever does (rule 13).
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Final, NoReturn, Protocol

# The most tokens the framing of the system text, or of one turn, may add to what its text holds.
FRAMING_TOKENS: Final = 64
NO_COST_LEFT: Final = "the cost left can't pay for a reply, so nothing was sent"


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
    """Replied gives the reply's text; couldn't check gives a reason. Both give the cost, except
    couldn't check with `cost_unread`, whose cost is 0. The text is left out of the `repr`, since a
    model wrote it."""

    answer: Said
    cost: int
    text: str = field(default="", repr=False)
    reason: str = ""
    cost_unread: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Said) or type(self.cost) is not int or self.cost < 0:
            raise ValueError("an answer is a `Said`, with a cost that's a whole number from 0")
        if (self.answer is Said.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; replied gives none")
        if self.answer is Said.COULDNT_CHECK and self.text:
            raise ValueError("couldn't check gives no text")
        if type(self.cost_unread) is not bool:
            raise ValueError("whether the cost was read is true or false")
        if self.cost_unread and (self.answer is not Said.COULDNT_CHECK or self.cost != 0):
            raise ValueError("a cost that wasn't read is couldn't check, with a cost of 0")

    def __bool__(self) -> NoReturn:
        raise TypeError("a send has two answers; compare its `answer` with `is`")


def couldnt(reason: str, cost: int = 0) -> ModelAnswer:
    return ModelAnswer(Said.COULDNT_CHECK, cost, reason=reason)


def cost_unread(reason: str) -> ModelAnswer:
    """Couldn't check for a reply whose usage can't be read."""
    return ModelAnswer(Said.COULDNT_CHECK, 0, reason=reason, cost_unread=True)


class TalksToAModel(Protocol):
    def send(self, conversation: Conversation, /, *, most_cost: int | None = None) -> ModelAnswer:
        """Send the whole conversation once, costing at most `most_cost` when it's given, and give
        the model's reply. Raises nothing for the vendor being down: that's couldn't check."""
        ...


def most_input_tokens(conversation: Conversation) -> int:
    """The most tokens the conversation can count as: every token holds at least one byte of its
    text, and the system text and each turn add at most `FRAMING_TOKENS` for their framing."""
    texts = (conversation.system, *(turn.text for turn in conversation.turns))
    return sum(len(text.encode()) + FRAMING_TOKENS for text in texts)


def whole_number(value: object) -> int | None:
    """`value` when it's a whole number from 0, as a vendor's usage counts tokens; otherwise
    None."""
    return value if type(value) is int and value >= 0 else None
