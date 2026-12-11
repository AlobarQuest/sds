"""Work the Warden closed, for the tests of whether its record says it was merged but not deployed.

`closed` adds the Warden's close to a record `tests/release/conftest.py` builds, at Release in
round 1 unless a test says otherwise. `retried` builds a record where Release's first call was
answered, the Warden retried, and the write was asked again under its retried name.
"""

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Closed, Outcome, Retried, StageLine, Stuck
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.release.not_deployed import merged_but_not_deployed
from sds.release.stage import PUT
from tests.orchestrator.conftest import START
from tests.release.conftest import INSTANCE, WORK, AtRelease, put_reply

WARDEN = Actor(ActorKind.WARDEN, "the Warden")


def after_retry(number):
    """The write's name after the Warden's retry `number`, written out here so a test doesn't read
    it from the code it checks."""
    return f"{PUT}, after the Warden's retry {number}"


def _at(stage, round, by):
    return {"work": WORK, "stage": stage, "round": round, "by": by, "at": START}


def closed(entries, stage=Stage.RELEASE, round=1):
    return (*entries, Closed(**_at(stage, round, WARDEN)))


def done_line(round=1):
    return StageLine(**_at(Stage.RELEASE, round, INSTANCE), outcome=Outcome.DONE, line="released")


def retried(first, then, stuck=True):
    """Release's call answered `first`; the work stuck on it, when `stuck`; the Warden's retry of
    it; and, when `then` isn't None, the write asked again and answered `then`."""
    before = AtRelease().reply(put_reply(first)).entries()
    after = AtRelease().reply(put_reply(first))
    if then is not None:
        after.reply(put_reply(then), name=after_retry(1))
    stuck_on = [Stuck(**_at(Stage.RELEASE, 1, INSTANCE), call_name=PUT)] if stuck else []
    retry = Retried(**_at(Stage.RELEASE, 1, WARDEN), call_name=PUT)
    return (*before, *stuck_on, retry, *after.entries()[len(before) :])


def read(entries):
    place = where_it_stands(WORK, entries)
    assert place is not None
    return merged_but_not_deployed(place, entries)
