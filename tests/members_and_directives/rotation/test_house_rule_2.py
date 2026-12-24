"""House rule 2, end to end: a secret SDS makes for itself is rotated on a schedule. The lane
reports each one past its rotation age, a setting with a declared default; the work is approved
under the house rule and rotated in place. A secret not past its age starts nothing, and an age
that couldn't be read is couldn't check, never fine."""

from dataclasses import dataclass, replace
from datetime import timedelta

import pytest

from sds.identity_and_secrets.secret_ages import Changed, ChangedAnswer
from sds.intake.answers import Taken
from sds.intake.rotation_lane import ROTATION_AGE, RotationLane, check_rotation_age
from sds.members_and_directives.people import Client
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import SecretToRotate, WhyRotate
from sds.orchestrator.kind_of_work import APPROVED_BY, THE_CLIENT_IS_TOLD, Approval
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.identity_and_secrets.rotation.conftest import NEW, SECRET
from tests.members_and_directives.rotation.conftest import NOW, STORE_MODULE


@dataclass
class Ages:
    """`SECRET`'s age is the answer given, and each other secret's is fresh."""

    client: Client
    answer: object

    def changed_at(self, name):
        return self.answer if name == SECRET else ChangedAnswer(name, Changed.AT, at=NOW)


class SecretsLane(RotationLane):
    """The lane, with what it reports of `SECRET`, and of the works it can't read."""

    def report(self, now):
        return tuple(each for each in super().report(now) if each.secret in (SECRET, None))


class Stop:
    def __init__(self, switch=Switch.CLEAR):
        self.switch = switch

    def ask(self, stage):
        return self.switch


def lane(flow, changed, stop=Switch.CLEAR, age=ROTATION_AGE, every=timedelta(seconds=1)):
    client = flow.world.vault.client
    return SecretsLane(
        client=client,
        works=flow.record,
        ages=Ages(client, changed),
        stop=Stop(stop),
        by=STORE_MODULE,
        rotation_age=age,
        every=every,
    )


def answered(report):
    assert report.answer is not None
    return report.answer


def changed(days_ago):
    return ChangedAnswer(SECRET, Changed.AT, at=NOW - timedelta(days=days_ago))


def test_house_rule_2_a_secret_past_its_rotation_age_is_rotated(flow):
    [report] = lane(flow, changed(91)).report(NOW)
    flow.work = answered(report).work

    assert flow.run().kind is StepKind.FINISHED

    [first] = flow.of(SecretToRotate)
    assert first.why is WhyRotate.PAST_ITS_AGE
    decide = flow.line_at(Stage.DECIDE)
    assert APPROVED_BY.read(decide.facts) is Approval.A_HOUSE_RULE
    assert "house rule 2" in decide.line
    assert THE_CLIENT_IS_TOLD.read(flow.line_at(Stage.PROPOSE).facts) is None
    assert flow.world.vault.main[SECRET] == NEW


def test_house_rule_2_a_secret_within_its_age_starts_nothing(flow):
    [report] = lane(flow, changed(89)).report(NOW)

    assert report.answer is None
    assert flow.record.works() == ()


def test_house_rule_2_the_age_is_a_setting(flow):
    [report] = lane(flow, changed(31), age=timedelta(days=30)).report(NOW)

    assert answered(report).taken is Taken.STORED
    assert ROTATION_AGE == timedelta(days=90)
    with pytest.raises(ValueError, match="positive"):
        check_rotation_age(timedelta(0))


@pytest.mark.parametrize(
    "answer",
    [
        ChangedAnswer(SECRET, Changed.COULDNT_CHECK, reason="the made-up store failed"),
        ChangedAnswer(SECRET, Changed.NOT_THERE),
        "not an answer",
    ],
)
def test_house_rule_2_an_age_that_couldnt_be_read_is_couldnt_check(flow, answer):
    [report] = lane(flow, answer).report(NOW)

    assert answered(report).taken is Taken.COULDNT_CHECK
    assert flow.record.works() == ()


def test_house_rule_2_the_wardens_stop_stops_the_lane(flow):
    [report] = lane(flow, changed(91), stop=Switch.STOPPED).report(NOW)

    assert answered(report).taken is Taken.COULDNT_CHECK
    assert flow.record.works() == ()


def test_house_rule_2_a_rotation_the_stop_held_starts_once_its_clear_not_at_the_next_run(flow):
    stop = Stop(Switch.STOPPED)
    held = replace(lane(flow, changed(91), every=timedelta(hours=1)), stop=stop)
    held.report(NOW)
    assert held.report(NOW + timedelta(minutes=1)) == ()

    stop.switch = Switch.CLEAR
    [started] = held.report(NOW + timedelta(minutes=2))
    assert answered(started).taken is Taken.STORED
    assert held.report(NOW + timedelta(minutes=3)) == ()


def test_house_rule_2_the_lane_run_again_starts_no_second_work(flow):
    [first] = lane(flow, changed(91)).report(NOW)
    [again] = lane(flow, changed(91)).report(NOW + timedelta(hours=1))

    assert answered(first).work == answered(again).work
    assert len(flow.record.works()) == 1


def test_house_rule_2_an_exposure_beside_a_rotation_for_its_age_is_a_rotation_of_its_own(flow):
    [scheduled] = lane(flow, changed(91)).report(NOW)

    exposed = flow.report(WhyRotate.EXPOSED)

    assert exposed.taken is Taken.STORED
    assert flow.record.works() == (answered(scheduled).work, exposed.work)


def test_house_rule_2_a_secret_past_its_age_stays_past_it_beside_an_exposures_rotation(flow):
    lane(flow, changed(91)).report(NOW)
    flow.report(WhyRotate.EXPOSED)

    # Verify's write-back changed the store's value, so the store says it changed just now.
    [again] = lane(flow, changed(0)).report(NOW + timedelta(hours=1))

    assert again.past
    assert len(flow.record.works()) == 2


def test_house_rule_2_the_age_is_read_from_the_last_switch_in_the_record_not_the_store(flow):
    [report] = lane(flow, changed(91)).report(NOW)
    flow.work = answered(report).work
    assert flow.run().kind is StepKind.FINISHED

    # The switch was at NOW: a store that says the secret is older, or newer, doesn't count.
    [fresh] = lane(flow, changed(200)).report(NOW + timedelta(days=1))
    [due] = lane(flow, changed(1)).report(NOW + timedelta(days=91))

    assert fresh.answer is None
    assert answered(due).taken is Taken.STORED
    assert answered(due).work != flow.work


def test_house_rule_2_a_rotation_that_didnt_switch_leaves_the_secret_due(flow):
    [started] = lane(flow, changed(91)).report(NOW)

    # Verify's write-back changed the store's value, so the store says it changed just now.
    [again] = lane(flow, changed(0)).report(NOW + timedelta(hours=1))

    assert answered(again).taken is Taken.STORED
    assert answered(again).work == answered(started).work


def test_house_rule_2_the_lane_runs_at_most_once_in_its_schedule(flow):
    each_hour = lane(flow, changed(91), every=timedelta(hours=1))

    first = each_hour.report(NOW)
    early = each_hour.report(NOW + timedelta(minutes=59))
    on_time = each_hour.report(NOW + timedelta(hours=1))

    assert (len(first), early, len(on_time)) == (1, (), 1)


@pytest.mark.parametrize(("days_ago", "past"), [(91, True), (90, True), (89, False)])
def test_house_rule_2_a_report_says_whether_the_secret_is_past_its_age(flow, days_ago, past):
    [report] = lane(flow, changed(days_ago)).report(NOW)
    assert report.past is past


def test_house_rule_2_a_secret_past_its_age_is_said_to_be_until_it_switches(flow):
    [started] = lane(flow, changed(91)).report(NOW)
    [held] = lane(flow, changed(0), stop=Switch.STOPPED).report(NOW + timedelta(hours=1))
    flow.work = answered(started).work
    assert flow.run().kind is StepKind.FINISHED
    [after] = lane(flow, changed(0)).report(NOW + timedelta(days=1))

    assert (started.past, held.past, after.past) == (True, True, False)


def test_house_rule_2_a_secret_whose_age_cant_be_read_is_never_said_to_be_young(flow):
    unread = ChangedAnswer(SECRET, Changed.COULDNT_CHECK, reason="the made-up store failed")
    [report] = lane(flow, unread).report(NOW)

    assert answered(report).taken is Taken.COULDNT_CHECK
    assert "the made-up store failed" in answered(report).reason
