"""Work a reported fact starts, at Propose, whose dependency update a hold on earlier work may hold
(rule 36, D-156, D-159). The earlier work is in the flow's own record: a fact started it, its
proposal version updated the dependency, and its change was rolled back and held. The versions are
made up and distinctive, so a reason or line that repeated one would be found."""

from sds.orchestrator.held_updates import HeldUpdate
from sds.propose.dependency import Dependency
from sds.record.member_entries import MemberName
from tests.orchestrator.held_updates.conftest import happened, held, proposed
from tests.orchestrator.propose.fact.conftest import CLIENT, MEMBER, NAME, OLD, with_dependency

HELD = "41.27.53"
THE_MEMBER_NAME = MemberName(client=CLIENT, name=MEMBER)
ANOTHER_MEMBER_NAME = MemberName(client=CLIENT, name="member-2")
EARLIER = "work-0"


def hold(flow, new=HELD, dependency=NAME, member=THE_MEMBER_NAME, work=EARLIER):
    """Earlier work in the flow's record, for `member`, that updated `dependency` to `new` and was
    held in round 1."""
    update = Dependency(name=dependency, old=OLD, new=new)
    for entry in (happened(work, member), proposed(work, dependency=update), held(work)):
        flow.record.add(entry)


def own(flow, kind):
    """The flow's own entries of `kind`, without the earlier work's."""
    return [entry for entry in flow.record.entries(flow.work) if type(entry) is kind]


def updating_to(flow, new):
    """The flow's own work updates the held dependency, from the same old version, to `new`."""
    with_dependency(flow, values=(NAME, OLD, new))


class HoldsReader:
    """Gives back the held updates it holds, whatever the record says, and counts its reads."""

    def __init__(self, *kept):
        self.kept = kept
        self.read = []

    def held_updates(self, member):
        self.read.append(member)
        return self.kept


class RaisingHolds(HoldsReader):
    def __init__(self, error):
        super().__init__()
        self.error = error

    def held_updates(self, member):
        self.read.append(member)
        raise self.error


def an_update(new=HELD, work=EARLIER, dependency=NAME):
    return HeldUpdate(work=work, round=1, dependency=dependency, new=new)
