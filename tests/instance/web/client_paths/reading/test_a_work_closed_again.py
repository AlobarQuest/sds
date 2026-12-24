"""The read route says a work the Warden closed a second time is closed (D-153): work the client
cancelled, or the Warden closed, that SDS stopped at Watch and report, then closed again. Its
cancel and its stop read as the record holds them."""

import pytest

from sds.instance.web.may_do import the_client_may
from sds.instance.web.record_reply import work_reply
from sds.orchestrator.place import where_it_stands
from sds.record.member_entries import MemberName
from sds.record.read_the_record import ShownWork
from tests.orchestrator.second_close.conftest import ENDINGS, Ending


def closed_again(how):
    """The entries of work ended `how`, stopped at Watch and report, then closed again."""
    ending = Ending(how)
    ending.stop()
    ending.close()
    assert ending.place().closed_again is not None
    return ending.flow.work, tuple(ending.flow.record.kept)


def what_it_says(place, how):
    assert (place["closed"], place["cancelled"], place["stopped"]) == (
        True,
        how == "cancelled",
        False,
    )


@pytest.mark.parametrize("how", ENDINGS)
def test_the_reply_says_a_work_closed_again_is_closed_and_not_stopped(how):
    work, entries = closed_again(how)
    shown = ShownWork(
        work=work,
        member=MemberName(client="client-1", name="member-1"),
        entries=entries,
        place=where_it_stands(work, entries),
        versions=(),
    )
    replied = work_reply(shown, the_client_may)["work"]
    what_it_says(replied["place"], how)


@pytest.mark.parametrize("how", ENDINGS)
def test_the_read_route_says_a_work_closed_again_is_closed_and_not_stopped(
    read_one, make_flow, how
):
    work, entries = closed_again(how)
    flow = make_flow(work)
    for entry in entries:
        flow.record.add(entry)
    what_it_says(read_one(work)["place"], how)
