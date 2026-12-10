"""The flow with a footprint reader joined, for the conveyor's read of a member's Release part.

`Reader` gives what its `gives` gives for each member it's asked about, and keeps each ask. A reader
that mustn't be asked fails the test: `pytest.fail` raises past the conveyor's `except Exception`.
"""

from dataclasses import replace

import pytest

from tests.orchestrator.conftest import Flow


class Reader:
    def __init__(self, gives):
        self.gives = gives
        self.asked = []

    def release_part(self, member):
        self.asked.append(member)
        return self.gives(member)


def never_asked(member):
    pytest.fail(f"the footprint was read for {member}")


class ReadingFlow(Flow):
    """`Flow`, with `release_parts` joined to its orchestrator."""

    def __init__(self, release_parts=None):
        super().__init__()
        self.release_parts = release_parts

    @property
    def orchestrator(self):
        return replace(super().orchestrator, release_parts=self.release_parts)
