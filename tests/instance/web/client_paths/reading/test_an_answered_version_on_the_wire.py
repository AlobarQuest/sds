"""The read route gives a version that already holds the client's answer as one they may not answer,
named by the reason's name."""

from sds.orchestrator.entries import Answer, Answered
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION
from tests.decide.conftest import WHO_ANSWERED
from tests.record.reading.conftest import asked_for


def test_an_answered_version_may_not_be_answered_and_names_why(read, make_flow):
    flow = asked_for(make_flow("work-a"))
    flow.record.add(
        Answered(
            work=flow.work,
            stage=Stage.DECIDE,
            round=1,
            by=WHO_ANSWERED,
            at=flow.now,
            number=1,
            fingerprint=fingerprint(VERSION),
            answer=Answer.APPROVE,
        )
    )
    response = read()
    assert response.status_code == 200
    [work] = response.json()["works"]
    [version] = work["versions"]
    assert (version["may_answer"], version["refusal"]) == (False, "ANSWERED")
