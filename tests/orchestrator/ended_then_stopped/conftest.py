"""Work closed or cancelled at Make or later that SDS then stopped where it stood, or that ran past
Watch and report's time limit; and stopped work the client then cancelled.

The Warden's and the client's acts refuse these until the last release reads what they'd add
(rule 29), so the entries are added here by hand, as the acts will add them.
"""

from sds.orchestrator.entries import Cancelled, Closed, Retried, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_account import account_of_the_second_close
from tests.orchestrator.ended_after_make.conftest import WARDEN


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def _here(flow):
    stage, round = flow.visits()[-1]
    return {"work": flow.work, "stage": stage, "round": round, "at": flow.now}


def stop(flow, number=1):
    entry = Stopped(**_here(flow), by=flow.instance, reason="a stop the test adds", number=number)
    flow.record.add(entry)
    return entry


def second_close(flow, number=1):
    account = account_of_the_second_close(place_of(flow), flow.record.entries(flow.work))
    entry = Closed(**_here(flow), by=WARDEN, account=account, ends_stop=number)
    flow.record.add(entry)
    return entry


def retry(flow, name=""):
    entry = Retried(**_here(flow), by=WARDEN, call_name=name)
    flow.record.add(entry)
    return entry


def cancel(flow):
    entry = Cancelled(**_here(flow), by=flow.client)
    flow.record.add(entry)
    return entry
