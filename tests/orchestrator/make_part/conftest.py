"""The flow with a footprint reader joined, for the conveyor's read of a member's Make part.

`Reader` gives what its `gives` gives for each member it's asked about, and keeps each ask.
`MakingFlow` is the shared flow with work someone asked for, whose first entry names its member, and
the reader joined in place of the shared flow's own. Its stages are the scripted ones, and its
Release part reader gives the member's app as one that doesn't deploy, so the work can finish.
"""

from sds.members_and_directives.footprint import DoesntDeploy, MakePart
from sds.members_and_directives.people import Client, Member
from sds.orchestrator.entries import Requested
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from tests.orchestrator.conftest import START
from tests.orchestrator.release_part.conftest import Reader as ReleaseReader
from tests.orchestrator.release_part.conftest import ReadingFlow

THE_CLIENT = Client("client-1", "made-up identification")
THE_MEMBER = Member("member-1", THE_CLIENT)
OTHER_MEMBER = Member("member-2", THE_CLIENT)
OTHER_CLIENTS_MEMBER = Member("member-1", Client("client-2", "made-up identification"))
EXPECTED = MemberName.of(THE_MEMBER)
# Distinctive, and a name the landlord gives, so a test can show it never reaches a refusal.
MARKED = "zz-make-marker-q4"
THE_PART = MakePart(THE_MEMBER, MARKED)


class Reader:
    def __init__(self, gives):
        self.gives = gives
        self.asked = []

    def make_part(self, member):
        self.asked.append(member)
        return self.gives(member)


def gives(member, part):
    """A reader's answer, whatever member it's asked about."""
    return lambda asked: (member, part)


class MakingFlow(ReadingFlow):
    def __init__(self, make_parts=None):
        super().__init__(ReleaseReader(gives(THE_MEMBER, DoesntDeploy(THE_MEMBER))))
        self.make_parts = make_parts
        self.record.add(
            Requested(
                work=self.work,
                stage=Stage.INTAKE,
                round=1,
                by=self.client,
                at=START,
                text="Show prices on the menu.",
                client=THE_CLIENT.name,
                member=THE_MEMBER.name,
            )
        )

    def given_at(self, stage):
        return self.stages[stage].given
