"""The query of `docs/operations/release-of-sds.md` for rotations that haven't finished, run as the
page gives it: it lists each one that where the work stands says hasn't finished, and no other."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from sds.identity_and_secrets.inventory import ROTATED
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.members_and_directives.people import Client
from sds.orchestrator.entries import Closed, Moved, Outcome, StageLine, WhyRotate
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import LAST, Stage
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.conftest import START, Flow, InMemoryRecord
from tests.record.pages.conftest import finished_works, put_in

PAGE = Path(__file__).parents[3] / "docs/operations/release-of-sds.md"
FLOW = Flow()


def moved(stage, round=1):
    return lambda at: Moved(**at, stage=stage, round=round, by=FLOW.instance)


def line(outcome, stage=LAST, round=1):
    return lambda at: StageLine(
        **at, stage=stage, round=round, by=FLOW.instance, outcome=outcome, line="made up"
    )


def closed(stage):
    return lambda at: Closed(**at, stage=stage, round=1, by=WHO_CLOSED)


# What the record holds after the rotation's first entry, and what `closed_at` gives.
STATES = {
    "not in the flow": ((), None),
    "at Release": ((moved(Stage.RELEASE),), None),
    "at the last stage, no line": ((moved(LAST),), None),
    "failed at the last stage": ((moved(LAST), line(Outcome.FAILED)), None),
    "a second round": ((moved(LAST), line(Outcome.DONE), moved(Stage.MAKE, 2)), None),
    "closed at Propose": ((moved(Stage.PROPOSE), closed(Stage.PROPOSE)), "Propose"),
    "closed at Make": ((moved(Stage.MAKE), closed(Stage.MAKE), moved(LAST)), "Make"),
    "done": ((moved(LAST), line(Outcome.DONE)), None),
    "nothing needed": ((moved(LAST), line(Outcome.NOTHING_NEEDED)), None),
}


def the_pages_query():
    [query] = re.findall(r"<<'SQL'\n(.*?)\n *SQL\n", PAGE.read_text(), re.S)
    return text(query)


@pytest.mark.parametrize("state", STATES)
def test_a_rotation_is_listed_until_it_has_finished(pages, fresh, state):
    then, closed_at = STATES[state]
    own = InMemoryRecord()
    fact = RotationFact(
        client="client-1",
        secret=ROTATED[0],
        why=WhyRotate.EXPOSED,
        fact="made up",
        by=FLOW.module_actor,
        at=START,
    )
    work = a_secret_to_rotate(own, Client("client-1", "a made-up login"), fact).work
    assert work is not None
    entries = [
        *own.entries(work),
        *(make({"work": work, "at": START + timedelta(minutes=1)}) for make in then),
    ]
    put_in(fresh, entries)
    finished_works(fresh, 3)

    with fresh.engine("running").connect() as connection:
        listed = [tuple(row) for row in connection.execute(the_pages_query())]

    place = where_it_stands(work, entries)
    if place is not None and place.finished:
        assert listed == []
    else:
        stands_at = None if place is None else place.stage.value
        assert listed == [(work, ROTATED[0], stands_at, closed_at)]
