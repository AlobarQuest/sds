"""Rule 7: only the client sets the client's directives. The Warden's login records no directive and
no version limit on any path that takes a body, and what the client records names them."""

import pytest

from sds.instance.web import wire
from tests.instance.web.parts.conftest import directive, limit

EVERY_PATH = (
    wire.ANSWERS,
    wire.REQUESTS,
    wire.CANCELS,
    wire.CLOSES,
    wire.RETRIES,
    wire.LIFTS,
    wire.SWITCHES,
    wire.CLIENTS_READS.parts,
    wire.WARDENS_READS.parts,
)


@pytest.mark.parametrize("body", [directive(), limit(), limit(None)], ids=["on", "set", "removed"])
@pytest.mark.parametrize("path", EVERY_PATH)
def test_rule_7_the_wardens_login_changes_no_directive_or_limit(
    client, headers, wardens_token, member_record, path, body
):
    kept = list(member_record.kept)
    response = client.post(path, json=body, headers=headers(wardens_token))
    assert response.status_code in {400, 405}
    assert member_record.kept == kept


@pytest.mark.parametrize("body", [directive(), limit()], ids=["a directive", "a limit"])
def test_rule_7_the_clients_login_changes_one_only_as_an_answer(
    client, headers, token, member_record, body
):
    for path in EVERY_PATH[1:]:
        assert client.post(path, json=body, headers=headers(token)).status_code in {400, 405}
    assert member_record.changes() == []
    assert client.post(wire.ANSWERS, json=body, headers=headers(token)).status_code == 200
    assert len(member_record.changes()) == 1
