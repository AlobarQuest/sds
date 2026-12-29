"""A rotation the Warden asked for, as the last release has to read it (rule 29): the record gives
it back, it goes through every stage, and it's no exposure, so the client is told of none. Nothing
writes one yet: `tests/record/last_release/test_rule_29.py` holds that."""

import pytest

from sds.intake.answers import Taken
from sds.intake.exposed_rotations_lane import ExposedRotationsLane
from sds.intake.rotation import rotation_work
from sds.members_and_directives.kinds_of_change import ROTATION
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed, SecretToRotate, WhyRotate
from sds.orchestrator.kind_of_work import THE_CLIENT_IS_TOLD
from sds.orchestrator.stages import Stage
from sds.record.rows import rows_for
from tests.identity_and_secrets.rotation.conftest import NEW, SECRET
from tests.members_and_directives.rotation.conftest import NOW, STORE_MODULE


@pytest.fixture
def asked_for(flow):
    """The flow with an open rotation the Warden asked for, as a later release will write it."""
    client, fact = flow.world.vault.client.name, "a made-up ask"
    flow.work = rotation_work(client, fact)
    flow.record.add(
        SecretToRotate(
            work=flow.work,
            stage=Stage.INTAKE,
            round=1,
            by=STORE_MODULE,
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
    rows = rows_for(first)
    row = rows.row_of(first)

    body = row["body"]
    assert isinstance(body, dict) and body["why"] == "the Warden asked for it"
    assert rows.entry_of(row | {"number": 1}) == first


def test_its_proposal_says_why_and_tells_the_client_of_no_exposure(asked_for):
    assert asked_for.run().kind is StepKind.FINISHED

    [proposed] = asked_for.of(Proposed)
    assert "App Wardens asked for it" in proposed.version.restatement
    assert "exposed" not in proposed.version.restatement
    assert THE_CLIENT_IS_TOLD.read(asked_for.line_at(Stage.PROPOSE).facts) is None
    assert asked_for.world.vault.main[SECRET] == NEW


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
