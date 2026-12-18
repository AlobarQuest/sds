"""Make for a change, through the real model loop, with a scripted model and the fake landlord and
GitHub module."""

from dataclasses import replace

import pytest

from sds.identity_and_secrets.landlord_launch_run import Network
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.instance.run_settings import MODEL_ATTEMPTS
from sds.make.attempt import Ended, read_ended
from sds.make.change import NUMBERS_A_RETRY
from sds.make.model_loop import NOT_ALLOWED, OFF_THE_LIST, TASKS_LINE, ModelLoop
from sds.members_and_directives.footprint import Migrations
from sds.orchestrator.budget import Budget
from sds.orchestrator.calls import ModelCall
from sds.orchestrator.conveyor import StationRaisedError, StepKind
from sds.orchestrator.entries import Called, Made, ModelSent, Replied
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from tests.make.change.conftest import (
    COMMIT,
    DONE,
    HEAD,
    LIMIT,
    PART,
    PATH,
    TASKS,
    TEST,
    WRITE,
    ChangeFlow,
    Model,
    launch_of,
)


def model_replies(flow):
    return [
        read_ended(entry.reply.data)
        for entry in flow.record.kept
        if isinstance(entry, Replied) and entry.by == flow.model_actor
    ]


def told(model, send):
    """What SDS last said to the model before its send numbered `send`, from 0."""
    return model.sent[send].turns[-1].text


def test_a_change_gets_the_rounds_commit_from_the_model_through_the_loop():
    flow = ChangeFlow(Model(WRITE, TEST, DONE)).run_at_make()

    [made] = [entry for entry in flow.record.kept if isinstance(entry, Made)]
    assert (made.candidate.commit, made.candidate.base) == (COMMIT, HEAD)
    assert flow.landlord.writes == [(launch_of(1), 1, (PATH,))]
    assert flow.landlord.runs == [(launch_of(1), 2, ("npm", "test"))]
    assert [asked.launch for asked in flow.github.writes] == [launch_of(1)]
    assert flow.landlord.removed == [launch_of(1)]
    assert flow.visits()[-1][0] is Stage.VERIFY


def test_a_change_to_a_migration_states_each_database_it_runs_on():
    migrations = Migrations("migrate", PATH.split("/")[0], ("db-resource-1", "db-resource-2"))
    flow = ChangeFlow(Model(WRITE, DONE), part=replace(PART, migrations=migrations)).run_at_make()

    [made] = [entry for entry in flow.record.kept if isinstance(entry, Made)]
    assert made.candidate.statement == (
        (ItemKind.DATABASE, "db-resource-1"),
        (ItemKind.DATABASE, "db-resource-2"),
    )


def test_the_model_is_told_the_approved_versions_tasks_from_the_record():
    model = Model(DONE)
    ChangeFlow(model).run_at_make(steps=8)

    brief = told(model, 0)
    assert all(task in brief for task in TASKS)


def test_a_version_with_no_tasks_in_the_record_tells_the_model_none():
    model = Model(DONE)
    ChangeFlow(model).run_at_make(steps=8, tasks=())

    assert f"{TASKS_LINE}none" in told(model, 0)


def test_the_model_is_told_the_commands_output():
    model = Model(WRITE, TEST, DONE)
    flow = ChangeFlow(model)
    flow.landlord.output = "zz-output-marker"
    flow.run_at_make()

    assert "zz-output-marker" in told(model, 2)


def test_a_command_the_work_doesnt_allow_is_refused_and_never_reaches_the_landlord():
    model = Model('{"action": "run", "command": ["npm", "run", "deploy"]}', WRITE, DONE)
    flow = ChangeFlow(model).run_at_make()

    assert flow.landlord.runs == []
    assert told(model, 1) == NOT_ALLOWED


def test_a_path_the_version_doesnt_name_is_refused_and_never_reaches_the_landlord():
    off = WRITE.replace(PATH, "app/other.py")
    model = Model(off, WRITE, DONE)
    flow = ChangeFlow(model).run_at_make()

    assert flow.landlord.writes == [(launch_of(1), 1, (PATH,))]
    assert told(model, 1) == OFF_THE_LIST.format(path="app/other.py")


def test_a_malformed_reply_ends_the_attempt_and_the_next_starts_in_a_new_launch():
    model = Model("Here is my change: " + WRITE, WRITE, DONE)
    flow = ChangeFlow(model).run_at_make()

    assert model_replies(flow) == [Ended.MALFORMED, Ended.DONE]
    assert flow.landlord.started == [1, 2]
    assert flow.landlord.removed == [launch_of(1), launch_of(2)]
    assert [asked.launch for asked in flow.github.writes] == [launch_of(2)]


def test_done_with_nothing_written_makes_nothing_and_the_next_attempt_follows():
    flow = ChangeFlow(Model(DONE, WRITE, DONE)).run_at_make()

    assert [asked.launch for asked in flow.github.writes] == [launch_of(1), launch_of(2)]
    assert flow.landlord.removed == [launch_of(1), launch_of(2)]
    assert flow.visits()[-1][0] is Stage.VERIFY


def test_a_command_run_with_the_network_open_ends_the_attempt():
    model = Model(TEST, DONE)
    flow = ChangeFlow(model)
    run = flow.landlord.run_in_launch
    flow.landlord.run_in_launch = lambda **named: replace(run(**named), network=Network.OPEN)
    flow.run_at_make(steps=8)

    assert len(model.sent) == 1
    assert model_replies(flow)[0] is Ended.LAUNCH_ENDED


def test_each_command_runs_with_the_installs_time_limit_after_the_network_is_closed():
    flow = ChangeFlow(Model(TEST, DONE))
    order = []
    close, run = flow.landlord.close_network, flow.landlord.run_in_launch
    flow.landlord.close_network = lambda launch: order.append("close") or close(launch)

    def running(**named):
        order.append(("run", named["time_limit_s"]))
        return run(**named)

    flow.landlord.run_in_launch = running
    flow.run_at_make()

    assert order[:2] == ["close", ("run", LIMIT)]


def test_the_budget_stops_the_work_on_its_attempts_and_starts_no_launch_past_them():
    flow = ChangeFlow(Model(*["not an action"] * 5))
    flow.budget = Budget(attempts=2, cost=100)
    flow.run_at_make()

    assert flow.step().kind is StepKind.STOPPED
    assert len(model_calls(flow)) == 2
    assert flow.landlord.started == [1, 2]


def test_a_spent_cost_starts_no_further_launch():
    model = Model(*["not an action"] * 5, cost=5)
    flow = ChangeFlow(model)
    flow.budget = Budget(attempts=4, cost=5)
    flow.run_at_make()

    assert flow.step().kind is StepKind.STOPPED
    assert flow.landlord.started == [1]


def test_each_send_is_told_the_cost_left_after_the_sends_before_it():
    model = Model(TEST, TEST, DONE, cost=3)
    flow = ChangeFlow(model)
    flow.budget = Budget(attempts=2, cost=100)
    flow.run_at_make()

    assert model.most_costs[:3] == [100, 97, 94]


def test_an_attempt_that_raises_keeps_each_sends_cost_in_the_record():
    flow = ChangeFlow(Model(WRITE, cost=4))
    flow.landlord.write_files = _raises
    with pytest.raises(StationRaisedError):
        flow.run_at_make()

    assert sends(flow) == [(1, 4)]
    assert cost_counted(flow) == 4


def test_a_restarts_sends_are_numbered_after_the_sends_before_it_and_all_are_counted():
    flow = ChangeFlow(Model(WRITE, cost=4))
    written = flow.landlord.write_files
    flow.landlord.write_files = _raises
    with pytest.raises(StationRaisedError):
        flow.run_at_make()
    flow.landlord.write_files = written
    flow.model = ModelLoop(
        flow.model_actor,
        Model(DONE, cost=2),
        flow.modules[SECRET_STORE],
        flow.record,
        clock=lambda: flow.now,
        sleep=lambda s: None,
    )
    flow.step()

    assert sends(flow) == [(1, 4), (2, 2)]
    assert cost_counted(flow) == 6


def _raises(**named):
    raise RuntimeError("the landlord's station broke")


def sends(flow):
    return [
        (entry.number, entry.cost) for entry in flow.record.kept if isinstance(entry, ModelSent)
    ]


def cost_counted(flow):
    place = where_it_stands(flow.work, flow.record.kept)
    assert place is not None
    return place.cost


def model_calls(flow):
    return [
        entry
        for entry in flow.record.kept
        if isinstance(entry, Called) and isinstance(entry.call, ModelCall)
    ]


def test_a_retrys_launches_are_numbered_after_every_launch_the_round_before_can_start():
    # The budget's last attempt, and the one after it that starts a launch before its model call
    # is refused.
    assert NUMBERS_A_RETRY >= MODEL_ATTEMPTS.highest + 1
