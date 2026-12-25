"""The client's instance's own work, a rotation, is on the client's page of works and the Warden's,
and each one's read of it alone gives it whole, with what was done, to which secret, and when."""

import pytest

from sds.orchestrator.entries import Called, Replied
from tests.identity_and_secrets.rotation.conftest import SECRET
from tests.instance.web.wardens_read.a_rotation.conftest import rotated

WHOSE = pytest.mark.parametrize("whose", ["the client's", "the Warden's"])


@WHOSE
def test_a_page_lists_it_with_no_member(record, get, whose):
    flow = rotated(record)

    page = get(whose)

    assert page["unread"] == []
    [listed] = page["works"]
    assert (listed["work"], listed["member"]) == (flow.work, None)


@WHOSE
def test_the_read_of_it_gives_every_entry_and_each_step_by_its_secrets_name(record, get, whose):
    flow = rotated(record)
    kept = record.entries(flow.work)

    work = get(whose, flow.work)["work"]

    assert work["member"] == {"client": "client-1", "name": None}
    assert [(entry["kind"], entry["name"], entry["at"]) for entry in work["entries"]] == [
        (type(entry).__name__, entry.name, entry.at.isoformat()) for entry in kept
    ]
    asks = [entry for entry in work["entries"] if entry["kind"] == Called.__name__]
    replies = [entry for entry in work["entries"] if entry["kind"] == Replied.__name__]
    assert len(asks) == len(replies) == 7
    assert all(f'"secret":"{SECRET}"' in entry["body"]["call"]["ask"] for entry in asks)
    assert all('"outcome":"done"' in entry["body"]["data"] for entry in replies)


@WHOSE
def test_a_closed_rotation_left_no_change_and_no_setting_behind(record, get, whose):
    flow = rotated(record, "closed at Release")

    place = get(whose, flow.work)["work"]["place"]

    assert place["closed"] is True
    assert place["merged_but_not_deployed"] is False
    assert place["setting_changed_but_not_deployed"] == []
