"""The model station's adapter for a client's own key at Anthropic's Messages API (D-170; rules 12,
13, 23, 30).

`AnthropicApi(model, prices, key, outbound, *, timeout)`: the model, a setting; the prices in US
cents for a million tokens, settings; `key`, which reads the client's key from the store at each
send (`sds.identity_and_secrets.model_secret.ModelSecret`); and the outbound guard. A send is one
`POST` to `/v1/messages` on `api.anthropic.com`, and nothing else is permitted. The key goes only
in its own header, as the guard's second secret, which the guard refuses to find in the body.

The reply is read strictly (rule 30): status 200, a JSON object whose `content` holds at least one
text block, and whose `usage` counts its input and output tokens as whole numbers. The reply's
text is the text blocks joined. Its cost is every token the usage counts, input, output, and
cache, at its price, rounded up to a whole cent, so a send is never counted as free. Anything else
is couldn't check, in fixed words: no reason repeats the vendor's text, the model's, or the key.
With no key, nothing is sent. A send given the most it may cost asks for at most the reply tokens
that cost leaves after the conversation at its most (`contract.most_input_tokens`), and sends
nothing when that's none.
"""

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.outbound import (
    HeaderSecret,
    NoAnswer,
    Outbound,
    Refused,
    seconds,
)
from sds.identity_and_secrets.values import SecretValue
from sds.modules.model_station.contract import (
    NO_COST_LEFT,
    Conversation,
    ModelAnswer,
    Said,
    cost_unread,
    couldnt,
    most_input_tokens,
    whole_number,
)

HOST: Final = "api.anthropic.com"
PATH: Final = "/v1/messages"
VERSION: Final = "2023-06-01"
HEADERS: Final = {
    "Content-Type": "application/json",
    "User-Agent": "sds-model-station/1",
    "anthropic-version": VERSION,
}
KEY_HEADER: Final = "x-api-key"
# The most tokens one reply may hold: room for a few whole files in one write.
MOST_REPLY_TOKENS: Final = 16_000
TOKENS_PRICED: Final = 1_000_000
INPUT_USAGE: Final = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
OUTPUT_USAGE: Final = "output_tokens"

NO_KEY: Final = "the client's key couldn't be read from the store"
NOT_SENT: Final = "the outbound guard refused the send"
NO_ANSWER: Final = "Anthropic's API gave no answer"
NO_USAGE: Final = "Anthropic's reply doesn't count its tokens"
NO_TEXT: Final = "Anthropic's reply holds no text"


@dataclass(frozen=True)
class Prices:
    """US cents for a million input tokens, and for a million output tokens."""

    input: int
    output: int

    def cost(self, input_tokens: int, output_tokens: int) -> int:
        cents = input_tokens * self.input + output_tokens * self.output
        return math.ceil(cents / TOKENS_PRICED)

    def most_output(self, input_tokens: int, most_cost: int) -> int:
        """The most output tokens that, after `input_tokens`, cost no more than `most_cost`."""
        left = most_cost * TOKENS_PRICED - input_tokens * self.input
        if self.output == 0:
            return MOST_REPLY_TOKENS if left >= 0 else 0
        return max(left // self.output, 0)


def permit(method: str, host: str, path: str) -> bool:
    return method == "POST" and host == HOST and path == PATH


class AnthropicApi:
    def __init__(
        self,
        model: str,
        prices: Prices,
        key: Callable[[], SecretValue | None],
        outbound: Outbound,
        *,
        timeout: float,
    ) -> None:
        if type(model) is not str or not model:
            raise ValueError("the model is a name")
        if type(prices) is not Prices:
            raise ValueError("the prices are a `Prices`")
        self._model = model
        self._prices = prices
        self._key = key
        self._outbound = outbound
        self._timeout = seconds(timeout)

    def __repr__(self) -> str:
        return f"AnthropicApi({self._model})"

    def send(self, conversation: Conversation, /, *, most_cost: int | None = None) -> ModelAnswer:
        most_tokens = MOST_REPLY_TOKENS
        if most_cost is not None:
            capped = self._prices.most_output(most_input_tokens(conversation), most_cost)
            most_tokens = min(most_tokens, capped)
        if most_tokens < 1:
            return couldnt(NO_COST_LEFT)
        key = self._key()
        if key is None:
            return couldnt(NO_KEY)
        try:
            reply = self._outbound.send(
                "POST",
                HOST,
                PATH,
                query=(),
                headers=HEADERS,
                permit=permit,
                credential=None,
                body=self._body(conversation, most_tokens),
                timeout=self._timeout,
                header_secret=HeaderSecret(KEY_HEADER, key),
            )
        except (Refused, ValueError):
            # Not swallowed: the guard refused before sending, which is couldn't check, in fixed
            # words, since the guard's words can name what was asked.
            return couldnt(NOT_SENT)
        except NoAnswer:
            # Not swallowed: no answer is couldn't check, in fixed words.
            return couldnt(NO_ANSWER)
        return answer_from(reply.status, reply.body, self._prices)

    def _body(self, conversation: Conversation, most_tokens: int) -> bytes:
        return json.dumps(
            {
                "model": self._model,
                "max_tokens": most_tokens,
                "system": conversation.system,
                "messages": [
                    {"role": turn.speaker.value, "content": turn.text}
                    for turn in conversation.turns
                ],
            }
        ).encode()


def answer_from(status: int, body: bytes, prices: Prices) -> ModelAnswer:
    """The answer Anthropic's reply gives: its text and cost, or couldn't check."""
    try:
        parsed = json.loads(body)
    except ValueError:
        # Not swallowed: a body that isn't JSON is couldn't check, in fixed words.
        parsed = None
    cost = _cost(parsed, prices)
    if status != 200:
        return couldnt(f"Anthropic's API answered {status}", cost or 0)
    if cost is None:
        return cost_unread(NO_USAGE)
    text = _text(parsed)
    if text is None:
        return couldnt(NO_TEXT, cost)
    return ModelAnswer(Said.REPLIED, cost, text=text)


def _cost(parsed: object, prices: Prices) -> int | None:
    usage = parsed.get("usage") if type(parsed) is dict else None
    if type(usage) is not dict:
        return None
    if INPUT_USAGE[0] not in usage:
        return None
    output = whole_number(usage.get(OUTPUT_USAGE))
    inputs = [whole_number(usage.get(name, 0)) for name in INPUT_USAGE]
    if output is None or any(count is None for count in inputs):
        return None
    return prices.cost(sum(count for count in inputs if count is not None), output)


def _text(parsed: object) -> str | None:
    content = parsed.get("content") if type(parsed) is dict else None
    if type(content) is not list:
        return None
    texts = [
        block["text"]
        for block in content
        if type(block) is dict and block.get("type") == "text" and type(block.get("text")) is str
    ]
    return "".join(texts) if texts else None
