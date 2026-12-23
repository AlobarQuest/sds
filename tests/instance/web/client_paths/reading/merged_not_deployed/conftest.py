"""A work the Warden closed at Release, put through the read's reply, for the tests of whether its
place says it was merged but not deployed."""

from sds.instance.web.record_reply import reply_of
from sds.orchestrator.place import where_it_stands
from sds.record.member_entries import MemberName
from sds.record.read_the_record import ShownWork
from tests.release.conftest import MEMBER, WORK

# The place of a work the Warden closed at Release in round 1, with no set, but for merged but not
# deployed.
CLOSED_AT_RELEASE = {
    "stage": "Release",
    "round": 1,
    "finished": False,
    "stopped": False,
    "cancelled": False,
    "closed": True,
    "setting_changed_but_not_deployed": False,
    "runs_while_the_branch_catches_up": None,
    "may_accept": False,
    "refusal": "CLOSED",
}


def place_in_the_reply(entries):
    shown = ShownWork(
        work=WORK,
        member=MemberName(client="client-1", name=MEMBER),
        entries=entries,
        place=where_it_stands(WORK, entries),
        versions=(),
    )
    [work] = reply_of((shown,), (), ())["works"]
    return work["place"]
