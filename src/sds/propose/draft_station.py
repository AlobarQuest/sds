"""Propose's draft station: the station a model call at Propose reaches (D-105, D-107, D-112, D-116;
rules 13, 21, 22, 23, 30).

The wiring builds it as `DraftStation(actor, model, record, *, size_limit, tries, clock, others)`:
the model's actor, which names the model; the model station's adapter (`TalksToAModel`), which
alone holds the vendor's credential (rule 13); the record, where the work's request and its tries
are read, and a try is added; the size limit's value; the draft's tries' value (`draft_tries`); the
clock a try's entry is stamped with; and the station a model call at any other stage goes to, Make's
model loop.

It takes only Propose's draft call. It sends the model `SYSTEM` and the call's ask, which is the
stage's fixed words and the request's text, and nothing else: the model never sees a secret. It
reads the reply with `read_draft`, given the client, the member, and the size limit, as the conveyor
reads it after. A reply the reader doesn't refuse, a draft or a case for the Warden, is the reply,
as the model, with the cost of every send for that call. Nothing it replies decides: the conveyor
reads the stored reply again, and writes the version or the case (rule 22).

Every send adds a `DraftTried` to the record, before any reply is given, with the try's number, its
cost, and, for a reply it can't use, the refusal. A reply the reader refuses, or the model station's
couldn't check, is couldn't check: it gives no reply yet. The next ask sends again, with the
refusal's fixed words after the ask, never the reply (rule 30), until it has sent `tries` of them.
After the last, it sends no more and gives no reply, so the work waits at Propose and its time limit
raises it as an alert (rule 21). The Warden's retry at Propose gives the round `tries` more: only
the tries after the last one are counted, and their numbers go on from the ones before. The tries
are counted from the record, so a restart gives none again, and the station keeps nothing in memory.
Each try is also logged with the work, the round, its number, its cost, and the refusal, never the
reply (rule 23). A reply it gave that the conveyor couldn't keep, such as when adding it failed, is
asked for again on the next ask, as a try more, under the same count.
"""

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Final, Protocol

import structlog

from sds.modules.model_station.contract import Conversation, Said, Speaker, TalksToAModel, Turn
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModelCall, Reply
from sds.orchestrator.entries import CaseForTheWarden, DraftTried, Entry, Requested
from sds.orchestrator.place import retried_here
from sds.orchestrator.stages import Stage
from sds.orchestrator.stations import Station
from sds.propose.draft import FLAG, Refused, check_size_limit, read_draft
from sds.propose.draft_tries import check_draft_tries
from sds.propose.refusals import Refusal
from sds.propose.stage import DRAFT_CALL, request_of
from sds.propose.what_it_may_touch import REQUEST_KINDS

LOG = structlog.get_logger(__name__)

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
# After the ask, on a try after one that wasn't used: the refusal's fixed words, never the reply.
AGAIN: Final = "Your last reply couldn't be used: {reason}. Reply again, as one JSON object."


class KeepsTries(Protocol):
    """The part of the record the station uses: the work's entries, for its request and its tries,
    and the one path that adds an entry, for a try."""

    def entries(self, work: str) -> Sequence[Entry]: ...

    def add(self, entry: Entry) -> None: ...


class DraftStation:
    def __init__(
        self,
        actor: Actor,
        model: TalksToAModel,
        record: KeepsTries,
        *,
        size_limit: int,
        tries: int,
        clock: Callable[[], datetime],
        others: Station,
    ) -> None:
        if type(actor) is not Actor or actor.kind is not ActorKind.MODEL:
            raise ValueError("the draft station replies as a model")
        check_size_limit(size_limit)
        check_draft_tries(tries)
        self._actor = actor
        self._model = model
        self._record = record
        self._size_limit = size_limit
        self._tries = tries
        self._clock = clock
        self._others = others

    def call(self, asking: Asked, /) -> Reply | None:
        """The draft, once it's one the reader doesn't refuse; or None while there's none."""
        if asking.stage is not Stage.PROPOSE:
            return self._others.call(asking)
        call = asking.call
        if not isinstance(call, ModelCall) or call.name != DRAFT_CALL:
            raise ValueError("the draft station takes only the draft call at Propose")
        entries = self._record.entries(asking.work)
        tried = tuple(
            entry for entry in entries if type(entry) is DraftTried and entry.round == asking.round
        )
        if len(tried) - _before_the_last_retry(entries, asking.round) >= self._tries:
            return None
        # Read before the send, so work with no request raises before anything is spent.
        request = request_of(asking.work, entries)
        said = self._model.send(Conversation(SYSTEM, (Turn(Speaker.SDS, _ask(call, tried)),)))
        reason = self._refusal(request, said.answer, said.text)
        # Kept before the reply is given, so a reply the conveyor doesn't keep is still a try.
        self._keep_the_try(asking, len(tried) + 1, said.cost, reason)
        if reason is not None:
            return None
        spent = sum(each.cost for each in tried) + said.cost
        return Reply(self._actor, said.text, cost=spent)

    def _refusal(self, request: Requested, answer: Said, text: str) -> Refusal | None:
        """Why the reply can't be given to the conveyor; None when it can."""
        if answer is Said.COULDNT_CHECK:
            return Refusal.MODEL_COULDNT_CHECK
        read = read_draft(
            text, client=request.client, member=request.member, size_limit=self._size_limit
        )
        return read.reason if isinstance(read, Refused) else None

    def _keep_the_try(self, asking: Asked, number: int, cost: int, reason: Refusal | None) -> None:
        tried = DraftTried(
            work=asking.work,
            stage=Stage.PROPOSE,
            round=asking.round,
            by=self._actor,
            at=self._clock(),
            number=number,
            cost=cost,
            reason=reason,
        )
        self._record.add(tried)
        if reason is None:
            return
        LOG.warning(
            "a model's draft at Propose couldn't be used",
            work=asking.work,
            round=asking.round,
            try_number=number,
            most_tries=self._tries,
            cost=cost,
            reason=reason.value,
        )


def _before_the_last_retry(entries: Sequence[Entry], round: int) -> int:
    """How many of the round's tries came before the Warden's last retry of it at Propose."""
    retries = retried_here(entries, Stage.PROPOSE, round)
    if not retries:
        return 0
    before = entries[: next(at for at, entry in enumerate(entries) if entry is retries[-1])]
    return sum(type(entry) is DraftTried and entry.round == round for entry in before)


def _ask(call: ModelCall, tried: Sequence[DraftTried]) -> str:
    """The call's ask; after a try whose draft was refused, with that refusal after it."""
    last = tried[-1].reason if tried else None
    if last is None:
        return call.ask
    return f"{call.ask}\n\n{AGAIN.format(reason=last.value)}"
