"""Rule 21: work that's asked for twice is done once. The lane and the Warden's report are two
processes, so each takes a turn on the record to look for a secret's open rotation and start one."""

import secrets
import threading
from collections import Counter
from contextlib import ExitStack

import pytest

from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.intake.exposure_report import ExposureReported, report_an_exposure
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import WhyRotate
from tests.instance.start.outside.test_readers import CLIENT_A, now
from tests.instance.start.outside.test_readers import outside_over as outside_over
from tests.record.conftest import started_record

WAITS = 0.5


@pytest.fixture
def outside(outside_over):
    with ExitStack() as stack:
        password = secrets.token_urlsafe(16)
        outside = outside_over(started_record(stack, password), password)
        yield outside
        outside.engine.dispose()


def scheduled(outside):
    """An open rotation of the same secret for its age."""
    fact = RotationFact(
        client=CLIENT_A,
        secret=RECORD_PASSWORD,
        why=WhyRotate.PAST_ITS_AGE,
        fact="past a made-up age",
        by=Actor(ActorKind.MODULE, "a made-up module"),
        at=now(),
    )
    return (a_secret_to_rotate(outside.record, outside.ages.client, fact).work,)


@pytest.mark.parametrize("before", [lambda outside: (), scheduled])
def test_rule_21_two_reports_at_once_start_one_rotation(outside, before):
    open_already = before(outside)

    def report(by):
        given = ExposureReported(
            client=CLIENT_A, secret=RECORD_PASSWORD, member=None, by=by, at=now()
        )
        return report_an_exposure(
            outside.record, outside.ages.client, outside.members, given
        ).answer.work

    found = []

    def second():
        with outside.rotation_turn():
            found.append(report("the second made-up Warden"))

    other = threading.Thread(target=second)
    with outside.rotation_turn():
        other.start()
        other.join(timeout=WAITS)
        assert found == []  # It waits for its turn before it looks.
        first = report("the first made-up Warden")
    other.join(timeout=10)

    assert found == [first]
    assert first not in open_already
    assert Counter(outside.record.works()) == Counter((*open_already, first))
