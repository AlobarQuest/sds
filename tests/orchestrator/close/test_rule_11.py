"""Rule 11, the Warden's close: a close names the Warden, as the login token checker names them."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Closed
from sds.record.errors import UnreadableEntryError
from sds.record.rows import entry_of, is_same_entry, row_of
from tests.orchestrator.close.conftest import WHO_CLOSED, closed

NOT_THE_WARDEN = [kind for kind in ActorKind if kind is not ActorKind.WARDEN]


def test_rule_11_only_the_warden_closes():
    assert Closed.by_whom == {ActorKind.WARDEN}


@pytest.mark.parametrize("kind", NOT_THE_WARDEN)
def test_rule_11_a_close_by_anyone_else_is_refused_at_the_entry(flow, kind):
    with pytest.raises(ValueError, match="can't be by"):
        closed(flow, by=Actor(kind, "someone"))


@pytest.mark.parametrize("kind", NOT_THE_WARDEN)
def test_rule_11_a_row_that_names_anyone_else_is_refused_at_the_record(flow, kind):
    row = row_of(closed(flow)) | {"by_kind": kind.value, "number": 1}
    with pytest.raises(UnreadableEntryError):
        entry_of(row)


def test_rule_11_a_close_comes_back_from_its_row_whole(flow):
    entry = closed(flow)
    assert is_same_entry(entry_of(row_of(entry) | {"number": 1}), entry)


def test_rule_11_the_path_names_the_warden_the_login_checker_names(flow, came, close):
    close()
    [entry] = flow.of(Closed)
    assert entry.by == WHO_CLOSED
