"""Work someone asked for, at Verify, and the client's answer to its round (D-132).

The reason is made up, so a search of the record finds it only where it was put.
"""

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall, Reply
from sds.orchestrator.entries import NotAccepted, Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage

REASON = "the totals are wrong, zq-reason-4417"
ENDED = "nothing was needed, because the client didn't accept round 1"
LATER = (Stage.RELEASE, Stage.WATCH_AND_REPORT)
NOT_YET = PersonCall(name="check by hand", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)


def not_accepted(flow, round=None, reason=REASON):
    flow.record.add(
        NotAccepted(
            work=flow.work,
            stage=Stage.RELEASE,
            round=round or flow.visits()[-1][1],
            by=flow.client,
            at=flow.now,
            reason=reason,
        )
    )


def something_happened(flow, approval=Approval.A_DIRECTIVE):
    for stage, fact in (
        (Stage.INTAKE, DOOR.said(Door.SOMETHING_HAPPENED)),
        (Stage.DECIDE, APPROVED_BY.said(approval)),
    ):
        flow.stages[stage].script = lambda given, stage=stage, fact=fact: Returned(
            Outcome.DONE, f"{stage.value} was done", facts=(fact,)
        )


def verify_waits_on_a_call(flow):
    """Verify has no line yet: it called a person, who hasn't replied."""
    flow.stages[Stage.VERIFY].calls_then_done(NOT_YET)
    flow.person.script = lambda placed: None


def the_person_replies(flow):
    flow.person.script = lambda placed: Reply(by=flow.client, data="checked")


def later_lines(flow):
    """Release's and Watch and report's lines, as (stage, round, outcome, line)."""
    return [
        (line.stage, line.round, line.outcome, line.line)
        for line in flow.of(StageLine)
        if line.stage in LATER
    ]
