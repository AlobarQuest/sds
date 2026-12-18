"""A made-up model that answers from a script, an in-memory record that holds one request, and the
station built over them the way the wiring builds it. Nothing here reaches out. The drafts are
`tests/propose/draft/conftest.py`'s."""

from datetime import UTC, datetime

from sds.modules.model_station.contract import ModelAnswer, Said, couldnt
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModelCall, Reply
from sds.orchestrator.entries import Requested
from sds.orchestrator.stages import Stage
from sds.propose.draft_station import DraftStation
from sds.propose.draft_tries import MOST_TRIES
from sds.propose.stage import ASK, DRAFT_CALL
from tests.orchestrator.conftest import InMemoryRecord
from tests.propose.draft.conftest import CLIENT, LIMIT, MEMBER

WORK = "work-1"
ASKED = "Add a page that lists the open invoices."
MODEL = Actor(ActorKind.MODEL, "model-1")
PERSON = Actor(ActorKind.PERSON_AT_THE_CLIENT, "a person")
AT = datetime(2026, 1, 1, tzinfo=UTC)
# Put in a refused reply, and looked for where it must never be.
WORDS = "words-of-a-refused-reply"
CANT_REACH = "the vendor couldn't be reached"


def replied(text, cost=2):
    return ModelAnswer(Said.REPLIED, cost, text=text)


def couldnt_check(cost=1):
    return couldnt(CANT_REACH, cost)


class ScriptedModel:
    """Gives its answers in order, and keeps each conversation it was sent."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.sent = []

    def send(self, conversation, /, *, most_cost=None):
        self.sent.append(conversation)
        return self.answers.pop(0)


def one_request():
    """A record in memory that holds the work's request."""
    record = InMemoryRecord()
    record.add(
        Requested(
            work=WORK,
            stage=Stage.INTAKE,
            round=1,
            by=PERSON,
            at=AT,
            text=ASKED,
            client=CLIENT,
            member=MEMBER,
        )
    )
    return record


class Others:
    """Stands for Make's model loop: keeps what it was asked, and replies."""

    def __init__(self):
        self.asked = []

    def call(self, asking, /):
        self.asked.append(asking)
        return Reply(by=MODEL, data="from the other station")


def station(model, others=None, record=None, tries=MOST_TRIES):
    return DraftStation(
        MODEL,
        model,
        one_request() if record is None else record,
        size_limit=LIMIT,
        tries=tries,
        clock=lambda: AT,
        others=others or Others(),
    )


def asked(round=1, stage=Stage.PROPOSE, name=DRAFT_CALL):
    call = ModelCall(name=name, ask=f"{ASK}\n\n{ASKED}")
    return Asked(work=WORK, stage=stage, round=round, call=call)
