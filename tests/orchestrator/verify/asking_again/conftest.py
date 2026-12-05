"""Verify's reads asked again: the flow of `tests/orchestrator/verify/conftest.py`, where each work
adds its own door's first entry, which names its member, and a reply the module couldn't check.

`asking` is a files read; `asking_locked` is a dependency update. Both are work something happened
to start.
"""

import pytest

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.files_changed_call import ASKED, reply
from sds.orchestrator.entries import Happened
from sds.orchestrator.kind_of_work import Door
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import given_to_a_stage
from sds.orchestrator.stages import Stage
from tests.orchestrator.verify.conftest import BASE, COMMIT, Updating, Verifying

MEMBER = "member-1"
# The module's own couldn't check, for the candidate's base and commit.
COULDNT_READ = reply(BASE, COMMIT, GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="made up"))


def first_entry(flow):
    return Happened(
        work=flow.work,
        stage=Stage.INTAKE,
        round=1,
        by=flow.module_actor,
        at=flow.now,
        client="client-1",
        member=MEMBER,
        fact="made-up fact",
        kind="made-up change",
    )


def given(flow):
    """What Verify's stage is given, as the work stands."""
    entries = flow.record.entries(flow.work)
    place = where_it_stands(flow.work, entries)
    assert place is not None
    return given_to_a_stage(place, entries)


@pytest.fixture
def asking(flow):
    verifying = Verifying(flow, Door.SOMETHING_HAPPENED)
    flow.record.add(first_entry(flow))
    return verifying


@pytest.fixture
def asking_locked(flow):
    updating = Updating(flow)
    flow.record.add(first_entry(flow))
    return updating
