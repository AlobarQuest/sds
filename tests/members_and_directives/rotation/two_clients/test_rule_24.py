"""Rule 24, with two clients: an exposed secret of one client's is dealt with at once and that
client is told, whether SDS can rotate it or not, and the other client is told nothing. How often
a client is told of one SDS can't rotate is in `tests/intake/exposure/test_rule_24.py`."""

from datetime import timedelta

from sds.identity_and_secrets.inventory import MODEL_SECRET
from sds.intake.answers import Taken
from sds.intake.exposure import ExposureFact, an_exposure
from sds.intake.exposure_lane import ExposureLane
from sds.members_and_directives.people import Portfolio
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import WhyRotate
from sds.orchestrator.kind_of_work import THE_CLIENT_IS_TOLD, TheClientIsTold
from sds.orchestrator.stages import Stage
from sds.record.work_pages import WaitsFor
from tests.members_and_directives.rotation.conftest import NOW, STORE_MODULE
from tests.record.reading.conftest import a_page

A_DAY = timedelta(days=1)


def _shown(one):
    """The exposures one client's Change Manager shows the client, from that client's record."""
    page = a_page(
        one.flow.record,
        people=frozenset({WaitsFor.THE_CLIENT}),
        members=Portfolio(one.client, []),
    )
    return [each.exposure.exposed.secret for each in page.exposures]


def _lane(one, raised):
    def raise_to_warden(report):
        raised.append((one.client.name, report.secret))
        return True

    return ExposureLane(
        works=one.flow.record,
        by=Actor(ActorKind.INSTANCE, f"the instance of {one.client.name}"),
        raise_to_warden=raise_to_warden,
        every=A_DAY,
    )


def test_rule_24_a_secret_sds_can_rotate_is_rotated_at_once_and_only_its_client_is_told(two):
    exposed, other = two
    before = other.everything()
    exposed.flow.report(WhyRotate.EXPOSED)

    assert exposed.flow.run().kind is StepKind.FINISHED

    assert exposed.change_manager.placed == exposed.new
    told = THE_CLIENT_IS_TOLD.read(exposed.flow.line_at(Stage.PROPOSE).facts)
    assert told is TheClientIsTold.THE_SECRET_IS_EXPOSED
    assert other.everything() == before
    assert other.flow.record.kept == []


def test_rule_24_a_secret_sds_cant_rotate_follows_its_setting_and_only_its_client_is_told(two):
    exposed, other = two
    fact = ExposureFact(
        client=exposed.client.name,
        secret=MODEL_SECRET,
        fact="found in a made-up log",
        by=STORE_MODULE,
        at=NOW,
    )
    answer = an_exposure(exposed.flow.record, Portfolio(exposed.client, []), fact)
    assert answer.taken is Taken.STORED
    raised = []
    lanes = [_lane(each, raised) for each in two]

    numbers = [
        [told.number for lane in lanes for told in lane.report(at)]
        for at in (NOW, NOW + A_DAY - timedelta(seconds=1), NOW + A_DAY)
    ]

    assert numbers == [[1], [], [2]]
    assert raised == [(exposed.client.name, MODEL_SECRET)] * 2
    assert (_shown(exposed), _shown(other)) == ([MODEL_SECRET], [])
    assert other.flow.record.kept == []
