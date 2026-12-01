"""Rule 23, the alert sender's part: the token goes only into the Authorization header, and no
secret leaves in an alert.

The token never shows in a URL, a body, another header, a `repr`, or an answer's reason. An alert
whose key, title, or message holds a secret's shape, or the token's value, is refused and nothing
is sent. Each secret's shape comes from `sds.record.secret_samples`, joined from pieces when the
tests run, and no failure message here shows one.
"""

import re

import pytest

from sds.identity_and_secrets.outbound import Refused, Reply
from sds.identity_and_secrets.values import SecretValue
from sds.modules.alert_hub.answers import Send
from sds.modules.alert_hub.sender import INGEST_PATH, AlertSender, permit_for
from sds.record.secret_samples import SECRET_SAMPLES

# A key holds only alert-hub's characters, so a key is tried with each shape written in them.
IN_A_KEY = re.compile(r"[A-Za-z0-9._:/-]+")
CASES = [
    (field, number)
    for number, (_, sample) in enumerate(SECRET_SAMPLES)
    for field in ("key", "title", "message")
    if field != "key" or IN_A_KEY.fullmatch(sample)
]


def test_rule_23_the_token_goes_only_in_the_authorization_header(sender, hub, made):
    sender.send(made.ALERT)
    [sent] = hub.sent
    assert made.TOKEN not in sent.url
    assert sent.body is not None
    assert made.TOKEN.encode() not in sent.body
    assert sent.headers["Authorization"] == f"Bearer {made.TOKEN}"
    others = [value for name, value in sent.headers.items() if name != "Authorization"]
    assert not any(made.TOKEN in value for value in others)


def test_rule_23_the_token_never_shows_in_the_senders_repr(sender, made):
    assert made.TOKEN not in repr(sender)
    assert made.TOKEN not in str(sender)


@pytest.mark.parametrize(
    ("field", "shape"), CASES, ids=[f"{f}, {SECRET_SAMPLES[n][0]}, {n}" for f, n in CASES]
)
def test_rule_23_an_alert_holding_a_secrets_shape_is_refused_and_sends_nothing(
    sender, hub, made, field, shape
):
    kind, sample = SECRET_SAMPLES[shape]
    text = f"sds:{sample}" if field == "key" else f"before {sample} after"
    answer = sender.send(made.alert(**{field: text}))
    assert answer.answer is Send.REFUSED
    assert kind in answer.reason
    assert text not in answer.reason
    assert text not in repr(answer)
    assert hub.sent == []


@pytest.mark.parametrize("field", ["title", "message"])
def test_rule_23_an_alert_holding_the_tokens_value_is_refused_and_sends_nothing(
    sender, hub, made, field
):
    answer = sender.send(made.alert(**{field: f"the token is {made.TOKEN}"}))
    assert answer.answer is Send.REFUSED
    assert made.TOKEN not in answer.reason
    assert hub.sent == []


def test_rule_23_a_body_holding_the_token_is_refused_by_the_guard(outbound, hub, token, made):
    with pytest.raises(Refused) as refused:
        outbound.send(
            "POST",
            made.HOST,
            INGEST_PATH,
            query=(),
            headers={"User-Agent": "a test"},
            permit=permit_for(made.HOST),
            credential=token,
            body=f'{{"title": "{made.TOKEN}"}}'.encode(),
            timeout=made.TIMEOUT,
        )
    assert made.TOKEN not in str(refused.value)
    assert hub.sent == []


def test_rule_23_an_echoed_token_never_reaches_an_answer(sender, hub, made):
    hub.answer(made.invalid(f"title: bad, token {made.TOKEN}"))
    refused = sender.send(made.ALERT)
    hub.answer(Reply(401, f'{{"error": "unauthorized: {made.TOKEN}"}}'.encode()))
    unanswered = sender.send(made.ALERT)
    for answer in (refused, unanswered):
        assert answer.answer is not Send.SENT
        assert made.TOKEN not in answer.reason
        assert made.TOKEN not in repr(answer)


def test_rule_23_alert_hubs_text_reaches_a_reason_only_redacted(sender, hub, made):
    kind, sample = SECRET_SAMPLES[2]
    hub.answer(made.invalid(f"title: must be 1-200 characters {sample}"))
    answer = sender.send(made.ALERT)
    assert answer.answer is Send.REFUSED
    assert sample not in answer.reason
    assert f"<{kind}>" in answer.reason


def test_rule_23_a_token_alert_hub_echoes_across_the_cut_leaves_no_part_of_it(sender, hub, made):
    hub.answer(made.invalid("x" * 190 + made.TOKEN))
    answer = sender.send(made.ALERT)
    assert answer.answer is Send.REFUSED
    assert made.TOKEN[:10] not in answer.reason


def test_rule_23_a_sender_error_that_holds_the_token_gives_only_its_type(sender, hub, made):
    hub.raises = OSError(f"connection reset while sending Bearer {made.TOKEN}")
    answer = sender.send(made.ALERT)
    assert answer.answer is Send.COULDNT_SEND
    assert made.TOKEN not in answer.reason
    assert "OSError" in answer.reason


def test_rule_23_a_token_that_cant_go_in_a_header_is_refused_without_repeating_it(
    outbound, hub, made
):
    token = SecretValue("made-up\r\nX-Other: value")
    answer = AlertSender(made.HOST, token, outbound, timeout=made.TIMEOUT).send(made.ALERT)
    assert answer.answer is Send.REFUSED
    assert token.reveal() not in answer.reason
    assert hub.sent == []
