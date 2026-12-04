"""Rule 25 for work a fact starts, at Propose: the reporting module's declarations act only on what
the work names: the member its `Happened` names, that fact, and its kind of change."""

from sds.orchestrator.entries import Proposed
from sds.record.member_entries import MemberName
from tests.orchestrator.propose.fact.conftest import CLIENT, MEMBER


def test_rule_25_only_the_work_s_member_is_read(fact_flow):
    fact_flow.step()
    assert fact_flow.members.read == [MemberName(client=CLIENT, name=MEMBER)]


def test_rule_25_the_version_names_only_the_work_s_member_and_kind(fact_flow):
    fact_flow.step()
    [proposed] = fact_flow.of(Proposed)
    happened = fact_flow.happened
    version = proposed.version
    assert (version.client, version.member, version.kind) == (
        happened.client,
        happened.member,
        happened.kind,
    )
