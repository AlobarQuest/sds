"""Intake's door for an exposed credential SDS can't rotate: one notice for one exposure, and what
it refuses."""

import pytest

from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.entries import WhyRotate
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
        {"why": WhyRotate.PAST_ITS_AGE},
        {"secret": "a_secret_the_inventory_doesnt_name"},
        {"secret": RECORD_PASSWORD},
        {"secret": ROTATES, "member": "member-1"},
        {"member": "   "},
    ],
    ids=[
        "past its age",
        "not the inventory's",
        "not the client's to rotate",
        "a member on a rotation",
        "a blank member",
    ],
)
def test_a_fact_that_isnt_whole_is_refused_and_starts_nothing(record, report, changes):
    answer = report(**changes)

    assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.NOT_WHOLE)
    assert record.kept == []


def test_a_notice_the_record_cant_list_is_couldnt_check(record, report):
    def broken():
        raise OSError("made-up failure")

    record.works = broken

    answer = report()
    assert answer.taken is Taken.COULDNT_CHECK
    assert "made-up failure" not in answer.reason
