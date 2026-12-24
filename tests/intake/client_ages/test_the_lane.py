"""The lane that tracks the age of each secret SDS doesn't rotate (App Wardens' security
standards): past the rotation age is failed, which the runner raises to the Warden; a read that
fails is couldn't check, never passed (build quality 2)."""

from datetime import UTC, datetime, timedelta

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import AGES_RAISED, ALERT_HUB_TOKEN, MODEL_SECRET
from sds.identity_and_secrets.secret_ages import Changed, ChangedAnswer
from sds.intake.client_ages_lane import ClientAgesLane
from sds.members_and_directives.people import Client

CLIENT = Client(name="client-made-up", identification="a passkey")
NOW = datetime(2026, 12, 18, 9, tzinfo=UTC)
AGE = timedelta(days=90)


class Ages:
    """Answers each name with `answer`, and keeps each name it's asked about."""

    client = CLIENT

    def __init__(self, answer):
        self.answer = answer
        self.asked = []

    def changed_at(self, name):
        self.asked.append(name)
        return self.answer(name)


def lane(answer, own=None):
    """The lane, with `answer` for the client's other project, and `own` for SDS's own project,
    whose secrets are fresh unless it's given."""
    return ClientAgesLane(
        client=CLIENT,
        ages=Ages(answer),
        own=Ages(own or changed(timedelta(0))),
        age=AGE,
        every=timedelta(hours=1),
    )


def of(secret, reports):
    [report] = [each for each in reports if each.secret == secret]
    return report


def changed(ago):
    return lambda name: ChangedAnswer(name, Changed.AT, at=NOW - ago)


def test_it_reads_each_secret_whose_age_is_raised_in_its_own_project():
    theirs, own = Ages(changed(timedelta(0))), Ages(changed(timedelta(0)))
    every = timedelta(hours=1)
    ClientAgesLane(client=CLIENT, ages=theirs, own=own, age=AGE, every=every).report(NOW)

    assert (theirs.asked, own.asked) == ([MODEL_SECRET], [ALERT_HUB_TOKEN])
    assert {MODEL_SECRET, ALERT_HUB_TOKEN} == set(AGES_RAISED)


def test_an_old_secret_of_the_wardens_fails_and_one_unread_holds_back_no_other():
    def unread(name):
        return ChangedAnswer(name, Changed.COULDNT_CHECK, reason="the made-up call failed")

    reports = lane(unread, own=changed(AGE)).report(NOW)
    assert of(ALERT_HUB_TOKEN, reports).answer is Answer.FAILED
    assert of(MODEL_SECRET, reports).answer is Answer.COULDNT_CHECK


def test_a_secret_younger_than_the_age_passes():
    report = of(MODEL_SECRET, lane(changed(AGE - timedelta(seconds=1))).report(NOW))
    assert report.answer is Answer.PASSED


def test_a_secret_at_the_age_or_older_fails_with_when_it_changed():
    report = of(MODEL_SECRET, lane(changed(AGE)).report(NOW))
    assert (report.secret, report.answer, report.changed) == (
        MODEL_SECRET,
        Answer.FAILED,
        NOW - AGE,
    )


@pytest.mark.parametrize(
    "answer",
    [
        lambda name: ChangedAnswer(name, Changed.COULDNT_CHECK, reason="the made-up call failed"),
        lambda name: ChangedAnswer(name, Changed.NOT_THERE),
        lambda name: (_ for _ in ()).throw(OSError("made-up failure")),
        lambda name: "not an answer",
    ],
    ids=["couldn't check", "not there", "raises", "not an answer"],
)
def test_a_read_that_fails_is_couldnt_check_never_passed(answer):
    report = of(MODEL_SECRET, lane(answer).report(NOW))
    assert report.answer is Answer.COULDNT_CHECK
    assert report.reason and "made-up failure" not in report.reason


def test_it_reads_again_only_once_its_interval_passed():
    reading = lane(changed(timedelta(days=1)))
    reading.report(NOW)

    assert reading.report(NOW + timedelta(minutes=59)) == ()
    assert len(reading.report(NOW + timedelta(hours=1))) == len(AGES_RAISED)
