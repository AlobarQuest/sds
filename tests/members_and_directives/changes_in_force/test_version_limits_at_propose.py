"""Propose stops an update by the member's version limits as the client last changed them. House
rule 7's patch goes past a limit, and the client is told of it only while there is one."""

from sds.members_and_directives.kinds_of_change import SECURITY_PATCH
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed, StageLine
from sds.orchestrator.kind_of_work import (
    THE_CLIENT_IS_TOLD,
    WHY_PROPOSE_ENDS_THE_WORK,
    TheClientIsTold,
    WhyProposeEndsTheWork,
)
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from sds.record.member_parts import VersionLimitSet
from sds.record.samples import CLIENT, NOON
from tests.members_and_directives.changes_in_force.conftest import THE_NAME, limit, onboard
from tests.members_and_directives.test_house_rule_7 import MEMBER as PATCHED
from tests.members_and_directives.test_house_rule_7 import HouseRule7Flow, known_with
from tests.orchestrator.propose.fact.conftest import NAME, FactFlow, with_dependency

GOES_ON = "it goes on"


def at_propose(reads):
    """New work that updates `NAME` to 8.0.0, with Propose's stage not yet run."""
    flow = FactFlow()
    flow.run_to(Stage.PROPOSE)
    with_dependency(flow)
    flow.version_limits = reads
    return flow


def proposed(reads):
    flow = at_propose(reads)
    flow.step()
    if flow.of(Proposed):
        return GOES_ON
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.PROPOSE]
    return WHY_PROPOSE_ENDS_THE_WORK.read(line.facts)


THE_LIMIT = WhyProposeEndsTheWork.THE_CLIENTS_VERSION_LIMIT


def test_a_limit_stops_an_update_only_as_it_was_last_changed(record, reads):
    assert proposed(reads) == GOES_ON
    for change, answer in (
        (limit(1, "8.0.0"), THE_LIMIT),
        (limit(2, "9.0.0"), GOES_ON),
        (limit(3, "7.9.0"), THE_LIMIT),
        (limit(4, None), GOES_ON),
        (limit(5, "8.0.0"), THE_LIMIT),
        (limit(1, None, dependency="another-dep"), THE_LIMIT),
    ):
        record.add(change)
        assert proposed(reads) == answer


def test_a_limit_set_before_there_were_changes_is_removed_by_one(record, reads):
    record.add(VersionLimitSet(member=THE_NAME, dependency=NAME, below="8.0.0", by=CLIENT, at=NOON))
    assert proposed(reads) == THE_LIMIT
    record.add(limit(2, None))
    assert proposed(reads) == GOES_ON


def test_a_record_that_cant_be_read_is_never_read_as_no_limit(record, reads, cant_be_read):
    record.add(limit(1, "8.0.0"))
    cant_be_read()

    flow = at_propose(reads)
    step = flow.step()

    assert step.kind is StepKind.REFUSED
    assert "couldn't be read" in step.reason
    assert flow.of(Proposed) == []


def test_house_rule_7s_patch_goes_past_a_limit_and_the_client_is_told_while_there_is_one(
    record, reads_of
):
    client_a = MemberName.of(PATCHED)
    onboard(record, client_a)
    for change, told in (
        (limit(1, "4.17.21", dependency="lodash", member=client_a), True),
        (limit(2, None, dependency="lodash", member=client_a), False),
    ):
        record.add(change)
        flow = HouseRule7Flow(known_with())
        flow.version_limits = reads_of(PATCHED.client)
        line = flow.line_at(Stage.PROPOSE)
        [version] = flow.of(Proposed)
        assert version.version.kind == SECURITY_PATCH.name
        assert (
            THE_CLIENT_IS_TOLD.read(line.facts) is TheClientIsTold.PAST_THE_VERSION_LIMIT
        ) is told
