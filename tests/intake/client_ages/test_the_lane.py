"""The lane that tracks the age of each of the client's own secrets (App Wardens' security
standards): past the rotation age is failed, which the runner raises to the Warden; a read that
fails is couldn't check, never passed (build quality 2)."""

from datetime import UTC, datetime, timedelta

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import CLIENTS_SECRETS, INVENTORY, MODEL_SECRET, Kind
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


def lane(answer):
    return ClientAgesLane(client=CLIENT, ages=Ages(answer), age=AGE, every=timedelta(hours=1))


def changed(ago):
    return lambda name: ChangedAnswer(name, Changed.AT, at=NOW - ago)


def test_it_reads_each_of_the_clients_own_secrets_and_no_other():
    ages = Ages(changed(timedelta(days=1)))
    ClientAgesLane(client=CLIENT, ages=ages, age=AGE, every=timedelta(hours=1)).report(NOW)

    assert MODEL_SECRET in CLIENTS_SECRETS
    assert ages.asked == list(CLIENTS_SECRETS)


def test_a_secret_younger_than_the_age_passes():
    [report] = lane(changed(AGE - timedelta(seconds=1))).report(NOW)
    assert report.answer is Answer.PASSED


def test_a_secret_at_the_age_or_older_fails_with_when_it_changed():
    [report] = lane(changed(AGE)).report(NOW)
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
    [report] = lane(answer).report(NOW)
    assert report.answer is Answer.COULDNT_CHECK
    assert report.reason and "made-up failure" not in report.reason


def test_it_reads_again_only_once_its_interval_passed():
    reading = lane(changed(timedelta(days=1)))
    reading.report(NOW)

    assert reading.report(NOW + timedelta(minutes=59)) == ()
    assert len(reading.report(NOW + timedelta(hours=1))) == len(CLIENTS_SECRETS)


def test_the_clients_secrets_are_each_one_the_inventory_gives_as_the_clients():
    assert CLIENTS_SECRETS == tuple(
        secret.name for secret in INVENTORY if secret.kind is Kind.CLIENTS
    )
