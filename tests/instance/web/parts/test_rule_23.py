"""Rule 23: no reply or log line about a directive or a version limit repeats the login token, what
arrived, or a row's text."""

import structlog

from tests.instance.web.parts.conftest import DEPENDENCY, MEMBER, limit


def test_rule_23_no_reply_or_log_line_repeats_what_arrived(
    client, headers, token, member_record, send
):
    with structlog.testing.capture_logs() as logs:
        replies = [send(body) for body in (limit(), limit("9.0.0"), limit("not a version", 1))]
        member_record.unread = {MEMBER}
        replies.append(send(limit(changes=1)))
        replies.append(client.get("/record/parts", headers=headers(token)).json())
    said = repr(logs)
    assert len(logs) >= 5
    for held in (token.reveal(), DEPENDENCY, "not a version", "zz-a-rows-text"):
        assert held not in said
        assert held not in repr(replies)
