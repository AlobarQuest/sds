"""The adapter for a client's own key at Anthropic's Messages API."""

import json

import pytest

from sds.modules.model_station.anthropic_api import (
    HOST,
    KEY_HEADER,
    NO_KEY,
    NO_TEXT,
    NO_USAGE,
    PATH,
)
from sds.modules.model_station.contract import Said
from tests.modules.model_station.conftest import CONVERSATION, MODEL, Sender, api, key

COUNTED = {"input_tokens": 1, "output_tokens": 1}


def test_a_send_posts_the_conversation_to_the_messages_api_and_reads_the_reply():
    sender = Sender()
    answer = api(sender).send(CONVERSATION)

    [(method, url, headers, body)] = sender.sent
    assert (method, url) == ("POST", f"https://{HOST}{PATH}")
    sent = json.loads(body)
    assert (sent["model"], sent["system"]) == (MODEL, CONVERSATION.system)
    assert sent["messages"] == [{"role": "user", "content": "Show prices on the menu."}]
    assert headers[KEY_HEADER] == key().reveal()
    assert (answer.answer, answer.text) == (Said.REPLIED, '{"action": "done"}')


def test_the_cost_is_every_token_at_its_price_rounded_up_to_a_cent():
    # 1,000 input tokens at 300 cents a million, and 500 output at 1,500: 1.05 cents, so 2.
    assert api(Sender()).send(CONVERSATION).cost == 2


@pytest.mark.parametrize(
    ("status", "body", "reason"),
    [
        (200, {"content": [], "usage": COUNTED}, NO_TEXT),
        (200, {"content": [{"type": "text", "text": "x"}]}, NO_USAGE),
        (
            200,
            {"content": [{"type": "text", "text": "x"}], "usage": {"output_tokens": 9}},
            NO_USAGE,
        ),
        (529, {"error": "zz-vendor-words", "usage": COUNTED}, "Anthropic's API answered 529"),
    ],
)
def test_a_reply_of_any_other_shape_is_couldnt_check_in_fixed_words(status, body, reason):
    answer = api(Sender(status, json.dumps(body).encode())).send(CONVERSATION)

    assert (answer.answer, answer.reason) == (Said.COULDNT_CHECK, reason)


def test_a_reply_that_isnt_json_is_couldnt_check():
    answer = api(Sender(200, b"not json")).send(CONVERSATION)

    assert (answer.answer, answer.reason) == (Said.COULDNT_CHECK, NO_USAGE)


def test_with_no_key_nothing_is_sent():
    sender = Sender()
    answer = api(sender, read=lambda: None).send(CONVERSATION)

    assert sender.sent == []
    assert (answer.answer, answer.reason) == (Said.COULDNT_CHECK, NO_KEY)
