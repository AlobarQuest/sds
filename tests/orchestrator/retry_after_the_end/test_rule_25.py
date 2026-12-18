"""Rule 25 and D-153: the rerun after the Warden's retry deletes only what a kept call names, and
each delete's call, naming the one round branch it may delete, is in the record before the GitHub
module is asked."""

import pytest

from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Replied
from sds.orchestrator.stages import Stage
from tests.orchestrator.retry_after_the_end.conftest import Stopping, closed_on_round_2


def each_delete_is_named_before_it_is_asked(stopping):
    kept = stopping.flow.record.kept
    replies = [
        (number, entry)
        for number, entry in enumerate(kept)
        if isinstance(entry, Replied) and entry.stage is Stage.WATCH_AND_REPORT
    ]
    assert replies
    for number, replied in replies:
        [called] = [
            entry
            for entry in kept[:number]
            if isinstance(entry, Called) and entry.key.name == replied.call_name
        ]
        call = called.call
        assert isinstance(call, ModuleCall)
        assert len(call.may_delete) == 1
        assert call.may_act_on == call.may_delete
        assert set(replied.reply.deleted) <= set(call.may_delete)


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_25_the_rerun_deletes_only_the_branch_its_kept_call_names(how):
    stopping = Stopping(how)
    stopping.stop()
    stopping.retry()
    asked_before = len(stopping.watching.github.placed)
    stopping.watching.run()
    [asked] = stopping.watching.github.placed[asked_before:]
    assert asked.call.may_delete == (round_branch(stopping.flow.work_name(), 1),)
    each_delete_is_named_before_it_is_asked(stopping)


def test_rule_25_with_two_round_branches_each_is_named_before_its_delete():
    stopping = closed_on_round_2()
    stopping.stop()
    stopping.retry(round=2)
    stopping.watching.run()
    each_delete_is_named_before_it_is_asked(stopping)
    deleted = [
        branch
        for entry in stopping.flow.of(Replied)
        if entry.stage is Stage.WATCH_AND_REPORT
        for branch in entry.reply.deleted
    ]
    assert sorted(deleted) == sorted(round_branch(stopping.flow.work_name(), n) for n in (1, 2))
