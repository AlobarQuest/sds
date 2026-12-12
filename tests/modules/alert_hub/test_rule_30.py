"""Rule 30, the alert sender's part: what it sends is checked against alert-hub's own limits before
it's sent, and alert-hub's reply is checked before it's used.

A field outside alert-hub's sets or limits is refused and nothing is sent. A reply that isn't one
alert-hub's source gives, or gives no answer, is couldn't send: never sent.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.alert_hub.answers import Send


@pytest.mark.parametrize(
    "changes",
    [
        {"severity": "error"},
        {"severity": "Critical"},
        {"severity": ""},
        {"status": "open"},
        {"status": "closed"},
        {"key": ""},
        {"key": "sds key"},
        {"key": "sds:example!"},
        {"key": "k" * 201},
        {"key": "sds:café"},
        {"title": ""},
        {"title": "   "},
        {"title": " a title with space around it "},
        {"title": "t" * 201},
        {"title": "Disk full\ufeff"},
        {"title": "\u3000Disk full"},
        {"message": "m" * 4001},
        {"kind": "page"},
        {"severity": None},
        {"title": 7},
        {"message": None},
    ],
)
def test_rule_30_a_field_outside_alert_hubs_sets_or_limits_is_refused_before_sending(
    sender, hub, made, changes
):
    answer = sender.send(made.alert(**changes))
    assert answer.answer is Send.REFUSED
    assert answer.reason
    assert hub.sent == []


def test_rule_30_a_notice_is_refused_by_name(sender, hub, made):
    answer = sender.send(made.alert(kind="notice"))
    assert answer.answer is Send.REFUSED
    assert "notice" in answer.reason
    assert hub.sent == []


def test_rule_30_a_title_is_counted_as_alert_hub_counts_it(sender, hub, made):
    # alert-hub counts JavaScript's string length: a character past U+FFFF counts as two.
    wide = "\U0001f6a8"
    assert sender.send(made.alert(title=wide * 100)).answer is Send.SENT
    assert sender.send(made.alert(title=wide * 101)).answer is Send.REFUSED
    assert len(hub.sent) == 1


def test_rule_30_a_title_is_trimmed_as_alert_hub_trims_it(sender, hub, made):
    # JavaScript's trim() leaves U+001F, which Python's strip() would remove.
    assert sender.send(made.alert(title="Disk full\x1f")).answer is Send.SENT
    assert len(hub.sent) == 1


def test_rule_30_a_body_past_alert_hubs_limit_is_refused_before_sending(sender, hub, made):
    # Within 4000 characters, but each is written as six bytes of JSON: past 16384 in all.
    answer = sender.send(made.alert(message="é" * 3000))
    assert answer.answer is Send.REFUSED
    assert "16384" in answer.reason
    assert hub.sent == []


@pytest.mark.parametrize(
    "key",
    [
        "sds:stuck:2026-12-01",
        "sds:stuck:20261201",
        "sds:stuck:1764590400",
        "sds:stuck:at-09:30",
        "sds:failed-round-1234",
    ],
)
def test_rule_30_a_key_holding_a_time_or_a_counter_is_refused(sender, hub, made, key):
    answer = sender.send(made.alert(key=key))
    assert answer.answer is Send.REFUSED
    assert "time or a counter" in answer.reason
    assert hub.sent == []


@pytest.mark.parametrize(
    "key", ["sds:work:w:held:r1", "sds:work:w:held:r1001", "sds:work:w:held:r43200"]
)
def test_rule_30_a_key_ending_in_one_raised_again_segment_is_sent(sender, hub, made, key):
    assert sender.send(made.alert(key=key)).answer is Send.SENT
    assert hub.sent[0].json["key"] == key


@pytest.mark.parametrize(
    "key",
    [
        "sds:work:w:held:r",
        "sds:work:w:held:r:x",
        "sds:work:w:held:r0",
        "sds:work:w:held:r01",
        "sds:work:w:held:r1:r2",
        "sds:work:w:held:r2:r3",
        "sds:work:w:held:r2:x",
        "sds:work:w:r1:held",
        "sds:work:w:r:held",
        "r1:sds:work:w:held",
        "r:sds:work:w:held",
        "r0:sds:work:w:held",
    ],
)
def test_rule_30_a_malformed_raised_again_segment_is_refused_by_name(sender, hub, made, key):
    answer = sender.send(made.alert(key=key))
    assert answer.answer is Send.REFUSED
    assert "raised-again segment" in answer.reason
    assert hub.sent == []


@pytest.mark.parametrize("key", ["sds:stuck:2026-12-01:r1", "sds:stuck:at-09:30:r2"])
def test_rule_30_a_time_or_a_counter_before_the_segment_is_still_refused(sender, hub, made, key):
    answer = sender.send(made.alert(key=key))
    assert answer.answer is Send.REFUSED
    assert "time or a counter" in answer.reason
    assert hub.sent == []


@pytest.mark.parametrize(
    "reply",
    [
        Reply(500, b'{"error": "internal"}'),
        Reply(502, b""),
        Reply(503, b""),
        Reply(504, b""),
        Reply(401, b'{"error": "unauthorized"}'),
        Reply(403, b""),
        Reply(429, b'{"error": "rate_limited"}'),
        Reply(404, b""),
        Reply(200, b'{"status": "accepted"}'),
        Reply(202, b"not json"),
        Reply(202, b"[]"),
        Reply(202, b'{"status": "accepted", "id": "x", "outcome": "created"}'),
        Reply(202, b'{"status": "accepted", "outcome": "created"}'),
        Reply(202, b'{"status": "accepted", "id": null, "outcome": "created"}'),
        Reply(202, b'{"status": "accepted", "id": "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d"}'),
        Reply(
            202,
            b'{"status": "accepted", "id": "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d",'
            b' "outcome": "notice"}',
        ),
        Reply(
            202,
            b'{"status": "accepted", "id": "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d",'
            b' "outcome": "resolved"}',
        ),
        Reply(202, b'{"status": "queued"}'),
        Reply(202, b'{"status": "dropped", "reason": "budget"}'),
        Reply(202, b'{"status": "accepted", "id": NaN, "outcome": "created"}'),
        Reply(400, b"not json"),
        Reply(400, b'{"error": "invalid", "details": "one"}'),
        Reply(400, b'{"error": "other"}'),
        Reply(413, b'{"error": "other"}'),
    ],
)
def test_rule_30_a_reply_alert_hub_doesnt_give_is_couldnt_send(sender, hub, made, reply):
    hub.answer(reply)
    answer = sender.send(made.ALERT)
    assert answer.answer is Send.COULDNT_SEND
    assert answer.reason
    assert len(hub.sent) == 1


def test_rule_30_no_answer_is_couldnt_send(sender, hub, made):
    hub.raises = TimeoutError()
    answer = sender.send(made.ALERT)
    assert answer.answer is Send.COULDNT_SEND
    assert "TimeoutError" in answer.reason


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_rule_30_a_redirect_is_couldnt_send(sender, hub, made, status):
    hub.answer(Reply(status, b""))
    answer = sender.send(made.ALERT)
    assert answer.answer is Send.COULDNT_SEND
    assert "redirect" in answer.reason


@pytest.mark.parametrize(
    ("status", "outcome", "alert_id"),
    [
        ("firing", "created", "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d"),
        ("firing", "reopened", "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d"),
        ("firing", "repeat", "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d"),
        ("resolved", "resolved", "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d"),
        ("resolved", "resolve_ignored", None),
    ],
)
def test_rule_30_an_accepted_reply_of_alert_hubs_shape_is_sent(
    sender, hub, made, status, outcome, alert_id
):
    hub.answer(made.accepted(outcome, alert_id))
    answer = sender.send(made.alert(status=status))
    assert answer.answer is Send.SENT
    assert answer.outcome == outcome
    assert answer.alert_id == alert_id
    assert answer.reason == ""


def test_rule_30_an_ignored_resolve_with_an_id_is_couldnt_send(sender, hub, made):
    hub.answer(made.accepted("resolve_ignored", made.ALERT_ID))
    assert sender.send(made.alert(status="resolved")).answer is Send.COULDNT_SEND


def test_rule_30_alert_hub_refusing_the_alert_is_refused_with_its_reason(sender, hub, made):
    hub.answer(made.invalid("title: must be 1-200 characters after trimming"))
    answer = sender.send(made.ALERT)
    assert answer.answer is Send.REFUSED
    assert "title: must be 1-200 characters after trimming" in answer.reason


def test_rule_30_a_body_alert_hub_finds_too_large_is_refused(sender, hub, made):
    hub.answer(Reply(413, json.dumps({"error": "too_large"}).encode()))
    answer = sender.send(made.ALERT)
    assert answer.answer is Send.REFUSED
    assert "too large" in answer.reason


def test_rule_30_an_info_alert_dropped_for_alert_hubs_budget_is_refused(sender, hub, made):
    hub.answer({"status": "dropped", "reason": "budget"})
    answer = sender.send(made.alert(severity="info"))
    assert answer.answer is Send.REFUSED
    assert "budget" in answer.reason


def test_rule_30_a_reply_naming_a_key_twice_is_couldnt_send(sender, hub, made):
    hub.answer(
        Reply(
            202,
            b'{"status": "accepted", "status": "accepted",'
            b' "id": "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d", "outcome": "created"}',
        )
    )
    answer = sender.send(made.ALERT)
    assert answer.answer is Send.COULDNT_SEND
    assert "isn't a JSON object" in answer.reason
