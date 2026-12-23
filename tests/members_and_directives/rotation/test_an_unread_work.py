"""Rule 21, for house rule 2's lane: a rotation that can't be read holds back its own secret, and
its report names the work. Any other work that can't be read holds back none, and one that can't be
said to be anyone's has a report of its own."""

from dataclasses import replace

import pytest

from sds.intake.answers import Taken
from sds.orchestrator.entries import Happened, SecretToRotate
from sds.record.errors import UnreadableEntryError
from sds.record.samples import every_kind
from tests.members_and_directives.rotation.test_house_rule_2 import (
    NOW,
    SECRET,
    answered,
    changed,
    lane,
)
from tests.orchestrator.conftest import InMemoryRecord

UNREAD = "a work that can't be read"


class RecordWithAnUnreadWork(InMemoryRecord):
    whose = True

    def entries(self, work):
        if work == UNREAD:
            raise UnreadableEntryError("zz-a-row-said")
        return super().entries(work)

    def opening(self, work):
        if work == UNREAD and not self.whose:
            raise UnreadableEntryError("zz-a-row-said")
        return super().opening(work)


@pytest.fixture
def unread(flow):
    flow.record = RecordWithAnUnreadWork()
    return flow


def opens(kind):
    return replace(next(each for each in every_kind(UNREAD) if type(each) is kind), work=UNREAD)


def test_rule_21_a_rotation_that_cant_be_read_holds_back_its_own_secret(unread):
    client = unread.world.vault.client.name
    unread.record.add(replace(opens(SecretToRotate), client=client, secret=SECRET))

    [report] = lane(unread, changed(91)).report(NOW)

    assert (report.secret, answered(report).taken) == (SECRET, Taken.COULDNT_CHECK)
    assert UNREAD in answered(report).reason
    assert unread.record.works() == (UNREAD,)


def test_rule_21_a_members_work_that_cant_be_read_holds_back_no_rotation(unread):
    unread.record.add(opens(Happened))

    [report] = lane(unread, changed(91)).report(NOW)

    assert answered(report).taken is Taken.STORED


def test_rule_21_with_no_one_to_say_whose_it_is_the_rotation_goes_on_and_a_report_says_so(unread):
    unread.record.add(opens(Happened))
    unread.record.whose = False

    rotated, unsaid = lane(unread, changed(91)).report(NOW)

    assert answered(rotated).taken is Taken.STORED
    assert (unsaid.secret, answered(unsaid).taken) == (None, Taken.COULDNT_CHECK)
    assert UNREAD in answered(unsaid).reason
