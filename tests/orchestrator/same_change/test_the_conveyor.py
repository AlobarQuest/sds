"""On the conveyor, with Verify's own stage: a rebuilt round of work someone asked for whose change
is the same goes to Release with SDS's acceptance; a different change, or one that couldn't be
compared, waits for the client's answer through the add-an-acceptance path (D-136, D-139)."""

import secrets

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import Refusal, Taken
from sds.modules.github import same_change_call
from sds.modules.github.same_change import Compared
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, AcceptedAsTheSameChange, NotAccepted, Outcome
from sds.orchestrator.stages import Stage
from sds.release.add_an_acceptance import Acceptance, AcceptanceArrival, add_an_acceptance
from tests.decide.conftest import KnowsOneToken
from tests.orchestrator.same_change.conftest import chain_to_its_line, rebuilt_to_its_line
from tests.orchestrator.verify.conftest import BASE, COMMIT

ASKS_THE_CLIENT = [Compared.DIFFERENT, Compared.COULDNT_CHECK]
LATER = (Stage.RELEASE, Stage.WATCH_AND_REPORT)


def answer(flow, round, given):
    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    arrived = AcceptanceArrival(work=flow.work, round=round, answer=given, token=token, at=flow.now)
    return add_an_acceptance(flow.record, KnowsOneToken(token), arrived)


def test_the_same_change_moves_to_release_with_sds_acceptance(rebuilding):
    flow = rebuilt_to_its_line(rebuilding, Compared.THE_SAME)
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.RELEASE, 2)
    [same] = flow.of(AcceptedAsTheSameChange)
    assert (same.stage, same.round, same.by, same.matched_round) == (
        Stage.RELEASE,
        2,
        flow.instance,
        1,
    )
    assert [entry.round for entry in flow.of(Accepted)] == [1]


def test_the_work_then_runs_through_release_with_no_wait(rebuilding):
    flow = rebuilt_to_its_line(rebuilding, Compared.THE_SAME)
    assert flow.run().kind is StepKind.FINISHED
    assert (Stage.WATCH_AND_REPORT, 2) in flow.visits()


def test_a_chain_names_the_round_verify_compared_with_past_sds_acceptance(rebuilding):
    flow = chain_to_its_line(rebuilding, Compared.THE_SAME)
    [*_, asked] = rebuilding.asked_rounds()
    assert (asked.accepted_base, asked.accepted_commit) == (BASE, COMMIT)
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.RELEASE, 3)
    third = [entry for entry in flow.of(AcceptedAsTheSameChange) if entry.round == 3]
    assert [entry.matched_round for entry in third] == [1]
    assert [entry.round for entry in flow.of(Accepted)] == [1]


@pytest.mark.parametrize("compared", ASKS_THE_CLIENT, ids=lambda one: one.name)
def test_a_change_not_the_same_waits_for_the_clients_acceptance(rebuilding, compared):
    flow = rebuilt_to_its_line(rebuilding, compared)
    assert flow.step().kind is StepKind.WAITING
    assert flow.of(AcceptedAsTheSameChange) == []
    found = answer(flow, 2, Acceptance.ACCEPT)
    assert found.taken is Taken.STORED
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.RELEASE, 2)
    assert flow.of(AcceptedAsTheSameChange) == []


@pytest.mark.parametrize("compared", ASKS_THE_CLIENT, ids=lambda one: one.name)
def test_the_clients_not_accepting_it_ends_the_work(rebuilding, compared):
    flow = rebuilt_to_its_line(rebuilding, compared)
    assert answer(flow, 2, Acceptance.NOT_ACCEPT).taken is Taken.STORED
    assert flow.run().kind is StepKind.FINISHED
    assert [entry.round for entry in flow.of(NotAccepted)] == [2]
    assert [(stage, round, outcome) for stage, round, outcome in flow.lines() if round == 2][
        -2:
    ] == [(stage, 2, Outcome.NOTHING_NEEDED) for stage in LATER]
    assert flow.of(AcceptedAsTheSameChange) == []


@pytest.mark.parametrize("given", list(Acceptance), ids=lambda one: one.name)
def test_the_clients_answer_to_the_same_change_is_refused(rebuilding, given):
    flow = rebuilt_to_its_line(rebuilding, Compared.THE_SAME)
    found = answer(flow, 2, given)
    assert found.taken is Taken.REFUSED
    assert found.refusal is Refusal.CANT_ACCEPT
    assert [entry.round for entry in flow.of(Accepted)] == [1]
    assert flow.of(NotAccepted) == []


def test_no_accepted_round_refuses_the_step_and_adds_nothing(rebuilding):
    """Verify's line says the same, yet no earlier round holds the client's acceptance: the writer
    has no round to name, so the step is refused by name and the record is left as it was."""
    flow = rebuilt_to_its_line(rebuilding, Compared.THE_SAME)
    kept = list(flow.record.kept)
    flow.record.kept[:] = [entry for entry in kept if not isinstance(entry, Accepted)]
    without = list(flow.record.kept)
    step = flow.step()
    assert step.kind is StepKind.REFUSED
    assert step.alert
    assert "no earlier round holds the client's acceptance" in step.reason
    assert flow.record.kept == without


def test_the_ask_names_the_rounds_it_compared(rebuilding):
    rebuilt_to_its_line(rebuilding, Compared.THE_SAME)
    [asked] = rebuilding.asked_rounds()
    assert isinstance(asked, same_change_call.Rounds)
    assert (asked.accepted_base, asked.accepted_commit) == (BASE, COMMIT)
