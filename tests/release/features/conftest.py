"""Work at Release for a member's app that deploys, with a feature off in the onboarding in force:
given to the stage by hand, or on the conveyor, where `off` gives the part each step reads."""

from dataclasses import replace

from sds.members_and_directives.readiness import ReadyFor
from tests.orchestrator.release_part.conftest import Reader
from tests.release.after_the_merge.conftest import gives
from tests.release.after_the_merge.deploys.conftest import THE_PART
from tests.release.conftest import THE_MEMBER

DEPLOY, MIGRATIONS = ReadyFor.DEPLOY, ReadyFor.MIGRATIONS


def part_with(*off):
    return replace(THE_PART, off=off)


def turned_off(at, *off):
    """`at`'s conveyor reads a part with each of `off` off, from its next step on."""
    at.reader = Reader(gives(THE_MEMBER, part_with(*off)))
    at.flow.release_parts = at.reader
    return at
