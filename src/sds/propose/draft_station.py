"""Propose's draft station: the station a model call at Propose reaches (D-105, D-107, D-112, D-116;
rules 13, 21, 22, 23, 30).

The wiring builds it as `DraftStation(actor, model, record, *, size_limit, others)`: the model's
actor, which names the model; the model station's adapter (`TalksToAModel`), which alone holds the
vendor's credential (rule 13); the record, where the work's request is read; the size limit's value;
and the station a model call at any other stage goes to, Make's model loop.

It takes only Propose's draft call. It sends the model `SYSTEM` and the call's ask, which is the
stage's fixed words and the request's text, and nothing else: the model never sees a secret. It
reads the reply with `read_draft`, given the client, the member, and the size limit, as the conveyor
reads it after. A reply the reader doesn't refuse, a draft or a case for the Warden, is the reply,
as the model, with the cost of every send for that call. Nothing it replies decides: the conveyor
reads the stored reply again, and writes the version or the case (rule 22).

A reply the reader refuses, or the model station's couldn't check, is couldn't check: it gives no
reply yet, and the next ask sends again, up to `MOST_TRIES` sends for the work's round. After the
last, it sends no more and gives no reply, so the work waits at Propose and its time limit raises
it as an alert (rule 21). Each such try is logged with the work, the round, the try's number, its
cost, and a reason in fixed words, never the reply (rule 23). The same call again gives the same
reply, while the instance runs; after a restart, a call with no stored reply has its tries again.
"""

from collections.abc import Sequence
from typing import Final, Protocol

import structlog

from sds.modules.model_station.contract import Conversation, Said, Speaker, TalksToAModel, Turn
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModelCall, Reply
from sds.orchestrator.entries import CaseForTheWarden, Entry, Requested
from sds.orchestrator.stages import Stage
from sds.orchestrator.stations import Station
from sds.propose.draft import FLAG, Refused, check_size_limit, read_draft
from sds.propose.stage import DRAFT_CALL, request_of
from sds.propose.what_it_may_touch import REQUEST_KINDS

LOG = structlog.get_logger(__name__)

# Sends for one work's round before the work waits for its time limit.
MOST_TRIES: Final = 3
MODEL_COULDNT_CHECK: Final = "the model station couldn't check"

_ITEMS: Final = ", ".join(f'"{kind.value}"' for kind in REQUEST_KINDS)
_CASES: Final = ", ".join(f'"{case.value}"' for case in CaseForTheWarden)
SYSTEM: Final = f"""You draft a proposal for a client's request to change one member: what exactly \
would change, and what it may touch. You only draft; what happens to it is for people and checks \
after you. Your reply is exactly one JSON object and nothing else, one of:
{{"restatement": "<the request, said plainly, as the client will read it>",
 "what_would_change": "<what exactly would change>",
 "may_touch": [["<what the item is>", "<the item>"], ...],
 "what_the_client_sees": "<what the client will see when it's done>",
 "breaks_asked_for": ["<a break in service the client asked for>", ...],
 "follow_ups": ["<a later change this one announces>", ...],
 "tasks": ["<one step of the work, for whoever makes the change>", ...]}}
  Each entry of may_touch names one item, and what it is is one of: {_ITEMS}. A file path is \
relative to the member's root and names one file, never a folder; a file to create is named by its \
path. tasks holds one step or more.
{{"{FLAG}": "<case>"}}
  when the request is one of: {_CASES}."""


class ReadsEntries(Protocol):
    """The one part of the record the station reads: the work's entries, for its request."""

    def entries(self, work: str) -> Sequence[Entry]: ...


class DraftStation:
    def __init__(
        self,
        actor: Actor,
        model: TalksToAModel,
        record: ReadsEntries,
        *,
        size_limit: int,
        others: Station,
    ) -> None:
        if type(actor) is not Actor or actor.kind is not ActorKind.MODEL:
            raise ValueError("the draft station replies as a model")
        check_size_limit(size_limit)
        self._actor = actor
        self._model = model
        self._record = record
        self._size_limit = size_limit
        self._others = others
        self._replies: dict[tuple[str, int], Reply] = {}
        self._tries: dict[tuple[str, int], int] = {}
        self._spent: dict[tuple[str, int], int] = {}

    def call(self, asking: Asked, /) -> Reply | None:
        """The draft, once it's one the reader doesn't refuse; or None while there's none."""
        if asking.stage is not Stage.PROPOSE:
            return self._others.call(asking)
        call = asking.call
        if not isinstance(call, ModelCall) or call.name != DRAFT_CALL:
            raise ValueError("the draft station takes only the draft call at Propose")
        key = (asking.work, asking.round)
        if key not in self._replies and self._tries.get(key, 0) < MOST_TRIES:
            self._try(key, call.ask)
        return self._replies.get(key)

    def _try(self, key: tuple[str, int], ask: str) -> None:
        work, round = key
        # Read before the send, so work with no request raises before anything is spent.
        request = request_of(work, self._record.entries(work))
        said = self._model.send(Conversation(SYSTEM, (Turn(Speaker.SDS, ask),)))
        self._spent[key] = self._spent.get(key, 0) + said.cost
        self._tries[key] = self._tries.get(key, 0) + 1
        reason = self._refusal(request, said.answer, said.text)
        if reason is None:
            self._replies[key] = Reply(self._actor, said.text, cost=self._spent[key])
            return
        LOG.warning(
            "a model's draft at Propose couldn't be used",
            work=work,
            round=round,
            try_number=self._tries[key],
            most_tries=MOST_TRIES,
            cost=said.cost,
            reason=reason,
        )

    def _refusal(self, request: Requested, answer: Said, text: str) -> str | None:
        """Why the reply can't be given to the conveyor, in fixed words; None when it can."""
        if answer is Said.COULDNT_CHECK:
            return MODEL_COULDNT_CHECK
        read = read_draft(
            text, client=request.client, member=request.member, size_limit=self._size_limit
        )
        return read.reason.value if isinstance(read, Refused) else None
