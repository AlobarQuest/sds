"""Propose's draft reader: a model's reply, read strictly, as one of three answers (rules 22, 30).

The reply is one JSON object. Either it holds a proposal's parts other than the client and the
member, which the caller gives from the work's request, and the kind of change, the dependency, and
the settings' values, which a model never says, with Propose's tasks for Make beside them; or it's a
flag, `{"comes_to_the_warden": <case>}`. Anything else is refused for a reason in `Refusal`, which
never repeats the reply. What it may touch names only the kinds a request may touch
(`REQUEST_KINDS`). The tasks are one or more texts, each given once: they're given beside the
proposal version, never in it, so its fingerprint doesn't cover them (D-112), and are read after the
size check, so a draft over the limit comes to the Warden whatever its tasks. They're kept in the
record only as part of the stored reply.

A model's flag is only a flag: the work comes to the Warden, called by a model. The size check
counts the items on what the change may touch before any proposal version is built (D-116): over
the size limit, the work comes to the Warden as too big, called by a module. The list is checked
whole before it's counted, so one that isn't a list is refused, never counted. The other parts are
read only for their shape before the count; their content is the proposal version's to check, and
it isn't built over the limit.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final

from sds.checks.json_object import object_from
from sds.instance.kinds import WrongTypeError
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import CASE_REFUSED, CaseForTheWarden, case_named
from sds.propose.proposal_version import CONTENT_BYTES, PARTS, ProposalVersion
from sds.propose.size_limit import SIZE_LIMIT
from sds.propose.what_it_may_touch import (
    REQUEST_KINDS,
    EntryRefusedError,
    UndeclaredKindError,
    WhatItMayTouch,
    check_text,
    entry_of,
)

FLAG: Final = "comes_to_the_warden"
# What the caller gives, from the work's request, and never the draft.
FROM_THE_CALLER: Final = ("client", "member")
# What no draft holds and no caller gives: a model never says the work's kind of change, the
# dependency it moves, or the advisory a patch fixes (rule 22). Nor does it write a setting's value:
# who may write one for a client's request isn't settled. So every version a draft makes holds none
# of the four.
NEVER_FROM_A_MODEL: Final = ("kind", "dependency", "advisory", "settings")
TASKS: Final = "tasks"
DRAFT_PARTS: Final = (frozenset(PARTS) - set(FROM_THE_CALLER) - set(NEVER_FROM_A_MODEL)) | {TASKS}


class Refusal(Enum):
    """Why a draft is refused. The words are fixed: none holds anything from the reply."""

    NOT_A_DRAFT = "the reply isn't one JSON object"
    OVER_ITS_BYTES = f"the reply is over {CONTENT_BYTES} bytes"
    PART_MISSING = "the draft is missing one of its parts"
    PART_NOT_ITS_OWN = "the draft holds a part that isn't one of its own"
    WRONG_SHAPE = "a part of the draft isn't of its shape"
    UNKNOWN_KIND = "what it may touch has an item of a kind that isn't declared"
    UNKNOWN_CASE = "the draft's flag isn't a case for the Warden"
    NOT_A_REQUESTS_KIND = "what it may touch has an item of a kind only a module writes"
    NOT_A_PROPOSAL = "a part of the draft isn't what a proposal version holds"
    TASKS_NOT_A_BREAKDOWN = "the draft's tasks aren't one or more texts, each given once"


@dataclass(frozen=True)
class Drafted:
    version: ProposalVersion
    tasks: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class ToTheWarden:
    """The work comes to the Warden: the case, and who called it."""

    case: CaseForTheWarden
    by: ActorKind

    def __post_init__(self) -> None:
        if type(self.case) is not CaseForTheWarden:
            raise ValueError(CASE_REFUSED)
        if self.by not in (ActorKind.MODEL, ActorKind.MODULE):
            raise ValueError("a case for the Warden is called by a model or a module")


@dataclass(frozen=True)
class Refused:
    reason: Refusal


type DraftAnswer = Drafted | ToTheWarden | Refused


class _RefusedError(Exception):
    def __init__(self, reason: Refusal) -> None:
        super().__init__(reason.value)
        self.reason = reason


def read_draft(reply: object, *, client: str, member: str, size_limit: int) -> DraftAnswer:
    """The answer for a model's reply. The client, the member, and the size limit are the caller's,
    and a value of theirs that can't be used is raised as the caller's mistake."""
    check_text(client, "the client")
    check_text(member, "the member")
    check_size_limit(size_limit)
    try:
        return _answer(_object_of(reply), client, member, size_limit)
    except _RefusedError as refused:
        return Refused(refused.reason)


def check_size_limit(size_limit: object) -> None:
    """Raise, naming the setting, for a size limit the setting doesn't allow."""
    try:
        allowed = SIZE_LIMIT.allows(SIZE_LIMIT.typed(size_limit))
    except WrongTypeError:
        allowed = False
    if not allowed:
        raise ValueError(f"{SIZE_LIMIT.name}: the value given isn't one the setting allows")


def _object_of(reply: object) -> dict[str, object]:
    if type(reply) is not str:
        raise _RefusedError(Refusal.NOT_A_DRAFT)
    # A character is at least one byte, so a reply with more characters is over without encoding.
    if len(reply) > CONTENT_BYTES:
        raise _RefusedError(Refusal.OVER_ITS_BYTES)
    try:
        size = len(reply.encode())
    except UnicodeEncodeError:
        # The error holds the whole reply; the refusal says why without it.
        raise _RefusedError(Refusal.NOT_A_DRAFT) from None
    if size > CONTENT_BYTES:
        raise _RefusedError(Refusal.OVER_ITS_BYTES)
    value = object_from(reply)
    if value is None:
        raise _RefusedError(Refusal.NOT_A_DRAFT)
    return value


def _answer(draft: dict[str, object], client: str, member: str, size_limit: int) -> DraftAnswer:
    if FLAG in draft:
        return _flagged(draft)
    if not set(draft) <= DRAFT_PARTS:
        raise _RefusedError(Refusal.PART_NOT_ITS_OWN)
    if set(draft) != DRAFT_PARTS:
        raise _RefusedError(Refusal.PART_MISSING)
    may_touch = _may_touch(draft["may_touch"])
    restatement = _text(draft["restatement"])
    what_would_change = _text(draft["what_would_change"])
    what_the_client_sees = _text(draft["what_the_client_sees"])
    breaks_asked_for = _texts(draft["breaks_asked_for"])
    follow_ups = _texts(draft["follow_ups"])
    # Counted when every part of a version is read, and before one is built (D-116).
    if may_touch.count > size_limit:
        return ToTheWarden(case=CaseForTheWarden.TOO_BIG, by=ActorKind.MODULE)
    tasks = _tasks(draft[TASKS])
    try:
        version = ProposalVersion(
            restatement=restatement,
            what_would_change=what_would_change,
            may_touch=may_touch,
            client=client,
            member=member,
            what_the_client_sees=what_the_client_sees,
            breaks_asked_for=breaks_asked_for,
            follow_ups=follow_ups,
        )
    except ValueError:
        # Its message names the part; the refusal's fixed words say only that one isn't right.
        raise _RefusedError(Refusal.NOT_A_PROPOSAL) from None
    return Drafted(version, tasks)


def _flagged(draft: dict[str, object]) -> ToTheWarden:
    if len(draft) != 1:
        raise _RefusedError(Refusal.PART_NOT_ITS_OWN)
    try:
        case = case_named(draft[FLAG])
    except ValueError:
        # The refusal is the case's own, which repeats nothing; this one names the flag.
        raise _RefusedError(Refusal.UNKNOWN_CASE) from None
    return ToTheWarden(case=case, by=ActorKind.MODEL)


def _may_touch(value: object) -> WhatItMayTouch:
    if type(value) is not list:
        raise _RefusedError(Refusal.WRONG_SHAPE)
    try:
        entries = tuple(entry_of(entry) for entry in value)
    except UndeclaredKindError:
        raise _RefusedError(Refusal.UNKNOWN_KIND) from None
    except EntryRefusedError:
        # Not a kind and an item, or a file path that names a folder (D-117): never counted.
        raise _RefusedError(Refusal.WRONG_SHAPE) from None
    if any(kind not in REQUEST_KINDS for kind, _ in entries):
        raise _RefusedError(Refusal.NOT_A_REQUESTS_KIND)
    try:
        return WhatItMayTouch(entries)
    except ValueError:
        # An empty list, an entry twice, or an item the list refuses.
        raise _RefusedError(Refusal.NOT_A_PROPOSAL) from None


def _text(value: object) -> str:
    if type(value) is not str:
        raise _RefusedError(Refusal.WRONG_SHAPE)
    return value


def _texts(value: object) -> tuple[str, ...]:
    if type(value) is not list:
        raise _RefusedError(Refusal.WRONG_SHAPE)
    return tuple(_text(text) for text in value)


def _tasks(value: object) -> tuple[str, ...]:
    tasks = _texts(value)
    if not tasks or len(set(tasks)) != len(tasks):
        raise _RefusedError(Refusal.TASKS_NOT_A_BREAKDOWN)
    for task in tasks:
        try:
            check_text(task, "a task")
        except ValueError:
            # Its message names only that a task isn't right; the refusal's fixed words say so.
            raise _RefusedError(Refusal.TASKS_NOT_A_BREAKDOWN) from None
    return tasks
