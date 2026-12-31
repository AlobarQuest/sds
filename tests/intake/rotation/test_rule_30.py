"""Rule 30, at Intake's door for a secret to rotate: the client a fact names is checked against the
client whose instance this is. Another client's is refused, and an instance whose client can't be
read is couldn't check. Neither keeps anything. What the Warden's ask gives is checked too."""

import pytest

from sds.identity_and_secrets.inventory import MODEL_SECRET, ROTATED
from sds.intake.answers import ANOTHER_CLIENT, Refusal, Taken
from sds.intake.exposure_report import ExposureReported, report_an_exposure
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Client
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import WhyRotate
from sds.record.errors import UnreadableEntryError
from tests.intake.exposure.conftest import NOW
from tests.intake.rotation.conftest import A_MINUTE
from tests.members_and_directives.rotation.conftest import NOW as ASKED
from tests.orchestrator.conftest import InMemoryRecord

OWN, ANOTHER = "testclient", "secondclient"
THE_CLIENT = Client(OWN, "a made-up login")


def by_a_module(record, client, named):
    fact = RotationFact(
        client=named,
        secret=ROTATED[0],
        why=WhyRotate.PAST_ITS_AGE,
        fact="past a made-up age",
        by=Actor(ActorKind.MODULE, "a made-up module"),
        at=NOW,
    )
    return a_secret_to_rotate(record, client, fact)


def by_the_wardens_report(record, client, named):
    report = ExposureReported(
        client=named, secret=ROTATED[0], member=None, by="a made-up Warden", at=NOW
    )
    return report_an_exposure(record, client, lambda: None, report).answer


@pytest.mark.parametrize("sent", [by_a_module, by_the_wardens_report])
def test_rule_30_a_rotation_is_only_for_the_client_whose_instance_it_is(sent):
    record = InMemoryRecord()

    refused = sent(record, THE_CLIENT, ANOTHER)
    assert refused.refusal is Refusal.NOT_A_MEMBER
    assert ANOTHER_CLIENT in refused.reason and ANOTHER not in refused.reason
    assert record.kept == []

    assert sent(record, THE_CLIENT, OWN).taken is Taken.STORED


@pytest.mark.parametrize("sent", [by_a_module, by_the_wardens_report])
@pytest.mark.parametrize("client", [Unread("made up"), None, OWN])
def test_rule_30_an_instance_whose_client_cant_be_read_is_couldnt_check(sent, client):
    record = InMemoryRecord()

    assert sent(record, client, OWN).taken is Taken.COULDNT_CHECK
    assert record.kept == []


@pytest.mark.parametrize(
    "name",
    ["", "a made-up name", "2026-12-16", "2026-12-16T12:00:00", "2026-12-16T13:00:00+01:00", "\0"],
)
def test_rule_30_a_name_that_no_ask_is_given_is_refused_and_not_repeated(flow, ask, name):
    answer = ask(name=name)

    assert (answer.taken, flow.record.kept) == (Taken.REFUSED, [])
    assert not name or name not in answer.reason


def test_rule_30_an_ask_from_a_time_to_come_is_refused(flow, ask):
    assert ask(ASKED + A_MINUTE, at=ASKED).taken is Taken.REFUSED
    assert flow.record.kept == []


def test_rule_30_a_secret_sds_doesnt_rotate_is_refused_and_not_repeated(flow, ask):
    answer = ask(secret=MODEL_SECRET)

    assert (answer.taken, flow.record.kept) == (Taken.REFUSED, [])
    assert MODEL_SECRET not in answer.reason


@pytest.mark.parametrize(
    ("why", "by", "asked"),
    [
        (WhyRotate.THE_WARDEN_ASKED, ActorKind.WARDEN, None),
        (WhyRotate.EXPOSED, ActorKind.MODULE, ASKED),
        (WhyRotate.PAST_ITS_AGE, ActorKind.MODULE, ASKED),
    ],
)
def test_rule_30_only_the_wardens_ask_says_when_it_was_asked(flow, send, why, by, asked):
    assert send(why, by, asked).refusal is Refusal.NOT_WHOLE
    assert flow.record.kept == []


def test_rule_30_an_ask_beside_a_rotation_that_cant_be_read_is_couldnt_check(flow, ask):
    flow.report(WhyRotate.PAST_ITS_AGE)
    entries = flow.record.entries

    def unread(work):
        raise UnreadableEntryError("a made-up entry")

    flow.record.entries = unread
    assert ask().taken is Taken.COULDNT_CHECK
    flow.record.entries = entries
    assert len(flow.record.works()) == 1
