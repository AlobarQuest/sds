"""A rotation the Warden asked for, as the last release has to read it (rule 29): the record gives
it back, it goes through every stage, and it's no exposure, so the client is told of none. Its first
entry is by the Warden, or by a module, which the last release could read too. Nothing writes one
yet: `tests/record/last_release/test_rule_29.py` holds that."""

import dataclasses

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE
from sds.intake.answers import Taken
from sds.intake.exposed_rotations_lane import ExposedRotationsLane
from sds.intake.rotation import rotation_work
from sds.members_and_directives.kinds_of_change import ROTATION
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Proposed, SecretToRotate, StageLine, WhyRotate
from sds.orchestrator.kind_of_work import APPROVED_BY, THE_CLIENT_IS_TOLD, Approval
from sds.orchestrator.stages import Stage
from sds.record.rows import rows_for
from tests.identity_and_secrets.rotation.conftest import NEW, SECRET
from tests.members_and_directives.rotation.conftest import NOW, STORE_MODULE, WARDEN
from tests.orchestrator.conftest import InMemoryRecord


class ReadBack(InMemoryRecord):
    """Keeps each entry as it's read back from the row it's written as."""

    def add(self, entry):
        rows = rows_for(entry)
        super().add(rows.entry_of(rows.row_of(entry) | {"number": 1}))


@pytest.fixture(params=[WARDEN, STORE_MODULE], ids=["by the Warden", "by a module"])
def asked_for(flow, request):
    """The flow with an open rotation the Warden asked for, as a later release will write it."""
    flow.record = ReadBack()
    client, fact = flow.world.vault.client.name, "a made-up ask"
    flow.work = rotation_work(client, fact)
    flow.record.add(
        SecretToRotate(
            work=flow.work,
            stage=Stage.INTAKE,
            round=1,
            by=request.param,
            at=NOW,
            client=client,
            secret=SECRET,
            why=WhyRotate.THE_WARDEN_ASKED,
            fact=fact,
            kind=ROTATION.name,
        )
    )
    return flow


def test_the_record_reads_it(asked_for):
    [first] = asked_for.of(SecretToRotate)

    body = rows_for(first).row_of(first)["body"]
    assert isinstance(body, dict) and body["why"] == "the Warden asked for it"
    assert first.the_warden_asked


def test_it_finishes_with_the_new_value_and_tells_the_client_of_no_exposure(asked_for):
    assert asked_for.run().kind is StepKind.FINISHED

    done = {each.stage for each in asked_for.of(StageLine) if each.outcome is Outcome.DONE}
    assert done == set(Stage)
    [proposed] = asked_for.of(Proposed)
    assert proposed.by == Actor(ActorKind.MODULE, MODULE)
    assert "App Wardens asked for it" in proposed.version.restatement
    assert "exposed" not in proposed.version.restatement
    assert THE_CLIENT_IS_TOLD.read(asked_for.line_at(Stage.PROPOSE).facts) is None
    assert asked_for.world.vault.main[SECRET] == NEW


def test_decide_approves_it_by_house_rule_2_alone_as_a_machine(asked_for):
    asked_for.run_to(Stage.MAKE)

    decide = asked_for.line_at(Stage.DECIDE)
    assert APPROVED_BY.read(decide.facts) is Approval.A_HOUSE_RULE
    assert "house rule 2" in decide.line and "house rule 1" not in decide.line
    assert "Warden" not in decide.line
    assert decide.by.kind is ActorKind.INSTANCE


def test_it_goes_on_from_the_line_the_last_release_wrote_at_decide(asked_for):
    asked_for.run_to(Stage.MAKE)
    kept = asked_for.record.kept
    decide = asked_for.line_at(Stage.DECIDE)
    olds = dataclasses.replace(
        decide, line=decide.line.replace("house rule 2", "house rule 1, house rule 2")
    )
    assert olds != decide
    kept[kept.index(decide)] = olds

    assert asked_for.run().kind is StepKind.FINISHED
    assert asked_for.world.vault.main[SECRET] == NEW


@pytest.mark.parametrize("why", [WhyRotate.EXPOSED, WhyRotate.PAST_ITS_AGE])
def test_the_warden_opens_one_only_because_the_warden_asked(asked_for, why):
    [first] = asked_for.of(SecretToRotate)

    with pytest.raises(ValueError, match="the Warden asked"):
        dataclasses.replace(first, by=WARDEN, why=why)
    assert dataclasses.replace(first, by=STORE_MODULE, why=why).why is why


def test_an_exposure_beside_it_is_a_rotation_of_its_own_and_an_age_finds_it(asked_for):
    work = asked_for.work

    aged = asked_for.report(WhyRotate.PAST_ITS_AGE, fact="past a made-up age")
    exposed = asked_for.report(WhyRotate.EXPOSED)

    assert aged.work == work
    assert (exposed.taken, exposed.work != work) == (Taken.STORED, True)


def test_it_is_never_raised_as_an_exposure(asked_for):
    lane = ExposedRotationsLane(asked_for.record, asked_for.stop)

    assert lane.report(NOW) == ()
    asked_for.run()
    assert lane.report(NOW) == ()
