"""Propose joined to the conveyor: its stage asks a made-up model for a draft, and the conveyor
reads the draft from the stored reply."""

import json

import pytest

from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Requested
from sds.orchestrator.stages import Stage
from sds.propose.draft import FLAG
from sds.propose.stage import ProposeStage
from sds.propose.what_it_may_touch import ItemKind

ASKED = "Add a page that lists the open invoices."
CLIENT = "client-1"
MEMBER = "member-1"
# Put in a refused draft, and looked for in the refusal. Area tests can't share helpers, so these
# builders are this directory's own.
WORDS = "words-of-a-refused-draft"


def parts(**changed):
    """A draft's parts that make a proposal version, with `changed` in place of any."""
    given = {
        "restatement": "Add a page that lists the open invoices.",
        "what_would_change": "A new page, and a link to it from the menu.",
        "may_touch": items(1),
        "what_the_client_sees": "An invoices page.",
        "breaks_asked_for": [],
        "follow_ups": [],
        "tasks": ["Write the invoices page, and link it from the menu."],
    }
    return given | changed


def reply(**changed):
    return json.dumps(parts(**changed))


def flag(case):
    return json.dumps({FLAG: case})


def items(count):
    return [[ItemKind.FILE_PATH.value, f"app/page_{number}.py"] for number in range(count)]


def requested(flow):
    return Requested(
        work=flow.work,
        stage=Stage.INTAKE,
        round=1,
        by=flow.client,
        at=flow.now,
        text=ASKED,
        client=CLIENT,
        member=MEMBER,
    )


@pytest.fixture
def drafting(flow):
    """Join Propose's stage, add the work's request, and have the model reply with `data`: a draft
    that makes a proposal version, unless the test says otherwise."""

    def join(data=None):
        flow.stages[Stage.PROPOSE] = ProposeStage()
        flow.record.add(requested(flow))
        said = reply() if data is None else data
        flow.model.script = lambda placed: Reply(by=flow.model_actor, data=said)
        return flow

    return join


def run_past_the_reply(flow):
    """Step until the model's reply to the draft call is in the record."""
    flow.run_to(Stage.PROPOSE)
    flow.step()
    flow.step()
