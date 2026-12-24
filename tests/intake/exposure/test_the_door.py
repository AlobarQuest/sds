"""Intake's door for an exposed credential SDS can't rotate: one notice for one exposure, and what
it refuses."""

import pytest

from sds.identity_and_secrets.inventory import (
    ALERT_HUB_TOKEN,
    RECORD_PASSWORD,
    WARDENS_SECRETS,
)
from sds.intake.answers import Refusal, Taken
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.exposures import Exposed
from tests.intake.exposure.conftest import ROTATES


def notices(record):
    return [entry for entry in record.kept if type(entry) is Exposed]


def test_the_same_fact_sent_again_finds_its_notice_and_adds_nothing(record, report):
    first, again = report(), report()

    assert (again.taken, again.work) == (Taken.STORED, first.work)
    assert len(notices(record)) == 1


def test_another_report_of_a_secret_still_open_finds_the_open_notice(record, report):
    first = report()
    second = report(fact="found in another made-up log")

    assert second.work == first.work
    assert len(notices(record)) == 1


def test_a_report_for_another_member_starts_its_own_notice(record, report):
    first = report(member="member-1")
    second = report(fact="found in another made-up log", member="member-2")

    assert second.work != first.work
    assert len(notices(record)) == 2


def test_a_new_exposure_after_the_mark_starts_a_new_notice(record, report, mark):
    first = report()
    mark(first.work)
    second = report(fact="found again in a made-up log")

    assert second.work != first.work
    assert len(notices(record)) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"secret": "a_secret_the_inventory_doesnt_name"},
        {"secret": RECORD_PASSWORD},
        {"secret": ROTATES},
        {"member": "   "},
        {"secret": ALERT_HUB_TOKEN, "member": "member-1"},
    ],
    ids=[
        "not the inventory's",
        "the record's password",
        "one SDS rotates",
        "a blank member",
        "a member for the Warden's secret",
    ],
)
def test_a_fact_that_isnt_whole_is_refused_and_starts_nothing(record, report, changes):
    answer = report(**changes)

    assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.NOT_WHOLE)
    assert record.kept == []


@pytest.mark.parametrize("secret", WARDENS_SECRETS)
def test_a_secret_only_the_warden_can_rotate_starts_a_notice(record, report, secret):
    assert report(secret=secret).taken is Taken.STORED

    [notice] = notices(record)
    assert (notice.secret, notice.member) == (secret, None)


def test_a_fact_a_person_reports_is_refused(record, report):
    answer = report(by=Actor(ActorKind.PERSON_AT_THE_CLIENT, "a-login-made-up"))

    assert answer.refusal is Refusal.NOT_BY_A_MODULE and record.kept == []


@pytest.mark.parametrize(
    "changes",
    [{"client": "another-client"}, {"member": "member-not-the-clients"}],
    ids=["another client", "another member"],
)
def test_a_fact_about_anyone_but_the_clients_members_is_refused(record, report, changes):
    answer = report(**changes)

    assert answer.refusal is Refusal.NOT_A_MEMBER and record.kept == []
    assert "member-not-the-clients" not in answer.reason


def test_members_that_cant_be_read_are_couldnt_check_and_keep_nothing(record, report):
    answer = report(members=Unread("made-up reason"))

    assert answer.taken is Taken.COULDNT_CHECK and record.kept == []


def test_a_notice_the_record_cant_list_is_couldnt_check(record, report):
    def broken():
        raise OSError("made-up failure")

    record.works = broken

    answer = report()
    assert answer.taken is Taken.COULDNT_CHECK
    assert "made-up failure" not in answer.reason
