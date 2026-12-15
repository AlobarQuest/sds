"""Rule 25, the GitHub station's part: a write acts only when its call names what it may act on,
a delete only when its call names the branch it deletes, and a reply names only what was acted
on."""

import pytest

from sds.modules.github import (
    branch_delete_call,
    head_call,
    put_call,
    revert_call,
    round_write_call,
)
from tests.modules.github.branch_delete.conftest import Delete
from tests.modules.github.revert.conftest import Revert as RevertMade
from tests.modules.github.round_write.conftest import ASKED
from tests.modules.github.station.conftest import MEMBER, github_call
from tests.modules.github.writes.conftest import Write

ROLLBACK = RevertMade.ROLLBACK
WRITES = {
    "a put": put_call.ask(Write.CANDIDATE, Write.VERIFIED),
    "a rollback": revert_call.ask(ROLLBACK.work, ROLLBACK.merged, ROLLBACK.before),
    "a round's write": round_write_call.ask(ASKED),
}


@pytest.mark.parametrize("ask", WRITES.values(), ids=WRITES.keys())
def test_rule_25_a_write_whose_call_names_nothing_to_act_on_is_refused_sending_nothing(
    station, github, tokens, read_out, ask
):
    with pytest.raises(ValueError):
        station.call(github_call(ask))
    assert (github.sent, tokens.asked, read_out.asked) == ([], [], [])


@pytest.mark.parametrize(
    ("may_act_on", "may_delete"),
    [((), ()), ((Delete.BRANCH,), ()), ((), (Delete.BRANCH,)), (("another",), ("another",))],
    ids=["naming nothing", "not naming it to delete", "not naming it to act on", "another"],
)
def test_rule_25_a_delete_whose_call_doesnt_name_its_branch_is_refused_sending_nothing(
    station, github, tokens, may_act_on, may_delete
):
    ask = branch_delete_call.ask(Delete.BRANCH, Delete.COMMIT)
    with pytest.raises(ValueError):
        station.call(github_call(ask, may_act_on=may_act_on, may_delete=may_delete))
    assert (github.sent, tokens.asked) == ([], [])


def test_rule_25_a_branch_left_is_neither_acted_on_nor_deleted(station, github):
    branch = Delete.BRANCH
    Delete.ready(github, Delete.errors("STALE_DATA"))
    Delete.on_head(github, Delete.THEIRS)
    asked = github_call(
        branch_delete_call.ask(branch, Delete.COMMIT), may_act_on=(branch,), may_delete=(branch,)
    )
    reply = station.call(asked)
    assert (reply.acted_on, reply.deleted) == ((), ())


READS_AND_WRITES = {
    "a read": head_call.ask_no_commit(),
    **WRITES,
}


@pytest.mark.parametrize("ask", READS_AND_WRITES.values(), ids=READS_AND_WRITES.keys())
def test_rule_25_a_call_but_the_delete_naming_something_to_delete_is_refused(
    station, github, tokens, ask
):
    asked = github_call(ask, may_act_on=(MEMBER, Delete.BRANCH), may_delete=(Delete.BRANCH,))
    with pytest.raises(ValueError):
        station.call(asked)
    assert (github.sent, tokens.asked) == ([], [])


@pytest.mark.parametrize("ask", WRITES.values(), ids=WRITES.keys())
def test_rule_25_a_write_for_another_member_is_refused_sending_nothing(
    station, github, tokens, read_out, ask
):
    with pytest.raises(ValueError):
        station.call(github_call(ask, may_act_on=("another-member",)))
    assert (github.sent, tokens.asked, read_out.asked) == ([], [], [])
