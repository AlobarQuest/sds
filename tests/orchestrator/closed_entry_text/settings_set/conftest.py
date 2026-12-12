"""Work with a statement of settings, stuck or waiting at Release, for the tests of what the
Warden's close says Release had set. The texts are written out here, so a test doesn't read them
from the code it checks."""

from sds.orchestrator.entries import Closed
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_account import account_of
from tests.release.conftest import BASE, COMMIT

CANDIDATE = f"the candidate {COMMIT}, on the base {BASE}"
MERGED = f"Release had merged {CANDIDATE}, and hadn't deployed it"


def set_and_not_deployed(names):
    return f"{MERGED}; Release had set {names} and hadn't deployed"


COULDNT_CHECK_THE_SETS = f"{MERGED}; Release couldn't check which settings it had set"


def account(setting):
    """The account a close would give now, read from the record."""
    entries = setting.flow.record.entries(setting.flow.work)
    place = where_it_stands(setting.flow.work, entries)
    assert place is not None
    return account_of(place, entries)


def the_close(setting):
    [closed] = setting.flow.of(Closed)
    return closed
