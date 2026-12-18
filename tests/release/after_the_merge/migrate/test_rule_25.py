"""Rule 25 for the migrations' runs: a run's call may act on the work's member alone and delete
nothing, and its ask names the footprint's app, the statement's database, the footprint's command,
and the commit, and nothing else. A reply that acted on anything but what its answer acts on raises
by name: done acted on the member, whatever its exit code; the other answers on nothing."""

import json

import pytest

from sds.orchestrator.calls import ModuleCall
from sds.release.calls import ActedOnError
from tests.release.after_the_merge.migrate.conftest import (
    COULDNT_RUN,
    FIRST,
    REFUSED_RUN,
    RUN_FIRST,
    exited,
    headed,
    run_reply,
    run_with,
)
from tests.release.conftest import MEMBER


def test_rule_25_a_run_may_act_on_the_member_alone_and_deletes_nothing():
    call = run_with(headed()).call
    assert isinstance(call, ModuleCall)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())
    assert set(json.loads(call.ask)) == {"app", "database", "command", "commit", "ask_id"}


@pytest.mark.parametrize(
    ("answer", "acted_on"),
    [
        (exited(0), ()),
        (exited(1), ()),
        (REFUSED_RUN, (MEMBER,)),
        (COULDNT_RUN, (MEMBER,)),
        (exited(0), (MEMBER, "another-member")),
    ],
)
def test_rule_25_a_reply_that_acted_on_other_than_its_answer_raises(answer, acted_on):
    at = headed().reply(run_reply(FIRST, answer, acted_on=acted_on), name=RUN_FIRST)
    with pytest.raises(ActedOnError):
        run_with(at)
