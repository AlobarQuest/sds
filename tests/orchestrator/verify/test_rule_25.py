"""Rule 25 at Verify: the files read and the locked version read act on nothing, so each call names
nothing to act on or delete, and the contract accepts it. A reply that says it acted on something
stops the work."""

from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import contract_problems, given_to_a_stage
from sds.orchestrator.stages import Stage
from sds.verify.dependency_move import LOCKED_VERSIONS
from sds.verify.stage import FILES_READ


def test_rule_25_the_files_read_may_act_on_and_delete_nothing(verifying):
    flow = verifying.to_verify()
    entries = flow.record.entries(flow.work)
    place = where_it_stands(flow.work, entries)
    assert place is not None
    given = given_to_a_stage(place, entries)
    returned = flow.stages[Stage.VERIFY].run(given)
    assert returned.call is not None
    assert (returned.call.may_act_on, returned.call.may_delete) == ((), ())
    assert given.named() == frozenset()
    assert contract_problems(given, returned) == ()


def test_rule_25_a_files_read_that_acted_on_something_stops_the_work(verifying):
    flow = verifying.flow
    files_read = verifying.files_read
    flow.module.script = lambda placed: Reply(
        by=flow.module_actor, data=files_read(placed).data, acted_on=("app/menu.py",)
    )
    verifying.to_verify()
    flow.step()
    assert flow.step().kind is StepKind.STOPPED
    assert verifying.replies() == []
    assert verifying.verify_lines() == []


def test_rule_25_the_locked_version_read_may_act_on_and_delete_nothing(updating):
    flow = updating.to_verify()
    flow.step()
    flow.step()
    entries = flow.record.entries(flow.work)
    place = where_it_stands(flow.work, entries)
    assert place is not None
    given = given_to_a_stage(place, entries)
    returned = flow.stages[Stage.VERIFY].run(given)
    assert returned.call is not None
    assert returned.call.name == LOCKED_VERSIONS
    assert (returned.call.may_act_on, returned.call.may_delete) == ((), ())
    assert given.named() == frozenset()
    assert contract_problems(given, returned) == ()


def test_rule_25_a_locked_version_read_that_acted_on_something_stops_the_work(updating):
    flow = updating.flow
    station = updating.station
    flow.module.script = lambda placed: Reply(
        by=flow.module_actor,
        data=station(placed).data,
        acted_on=("app/menu.py",) if placed.call.name == LOCKED_VERSIONS else (),
    )
    updating.to_verify()
    for _ in range(3):
        flow.step()
    assert flow.step().kind is StepKind.STOPPED
    assert [replied.name for replied in updating.replies()] == [FILES_READ]
    assert updating.verify_lines() == []
