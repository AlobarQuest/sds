"""Putting Change Manager's credential back where it's placed, when the instance refuses what Change
Manager holds: a new container holds none, since the landlord places the file in a running one.

`PutBack.run` places the value the store holds now, through the landlord's place ask, and then asks
for a fresh check and goes by its answer, never by the landlord's word. It's the same value, so it
changes no secret and needs no work through the flow. A new value is only ever a rotation's.

It never works against a rotation. It places nothing unless it's its turn (`placing_turn`) and the
record shows no rotation of this secret that has asked for its switch and hasn't ended
(`rotation_record.Rotating.may_be_switching`): from that ask on, the store can hold the older value.
A record that can't be read counts as such a rotation. The Warden's stop is asked last, right before
the place (rule 35). Running it again is safe: it's the same place of the same value (rule 21).

Each place is one log line, naming the instance as who acted (rule 11), with the landlord's answer,
and the check after it is another. The value goes from the store to the place ask alone: no answer,
log line, or error here holds it, or a fingerprint of it (rule 23).
"""

from collections.abc import Callable, Mapping
from enum import Enum
from typing import Final, NoReturn, Protocol

import structlog

from sds.change_manager.places import CREDENTIAL_FILE
from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL
from sds.identity_and_secrets.landlord_place import Place, PlaceAnswer
from sds.identity_and_secrets.placing_turn import PlacingTurn
from sds.identity_and_secrets.rotation_record import ROTATING
from sds.identity_and_secrets.store import Read, SecretStore, read
from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.record.work_list import Gist, UnreadWork

LOG = structlog.get_logger(__name__)


class PutBackAnswer(Enum):
    BACK = "it's placed again, and the instance takes it"
    HELD = "the Warden's stop holds the place"
    ROTATING = "a rotation of it may be under way, so nothing is placed"
    NO_VALUE = "the store didn't give its value, so nothing is placed"
    REFUSED = "the landlord refused to place it"
    COULDNT_PLACE = "the landlord couldn't check the place"
    STILL_REFUSED = "it's placed again, and the instance still refuses what Change Manager holds"
    UNSURE = "it's placed again, and Change Manager's check of it couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a put-back has several answers; compare it with `is`")


_NOT_PLACED: Final = {
    Place.REFUSED: PutBackAnswer.REFUSED,
    Place.COULDNT_CHECK: PutBackAnswer.COULDNT_PLACE,
}
_CHECKED: Final = {
    Answer.PASSED: PutBackAnswer.BACK,
    Answer.FAILED: PutBackAnswer.STILL_REFUSED,
    Answer.COULDNT_CHECK: PutBackAnswer.UNSURE,
}


class ReadsWorks(Protocol):
    def gists[T](
        self, gist: Gist[T], named: Callable[[str], bool] | None = None
    ) -> Mapping[str, T | UnreadWork]: ...


class PutBack:
    """`by` is the instance, which acts. `place` is the landlord's place ask, for Change Manager's
    container the landlord names `container`. `taken` asks Change Manager for a check begun after
    the ask, of whether the instance takes what it holds. `turn` is shared with the rotation's
    switch."""

    def __init__(
        self,
        *,
        by: Actor,
        store: SecretStore,
        works: ReadsWorks,
        place: Callable[[str, str, SecretValue], PlaceAnswer],
        container: str,
        taken: Callable[[], Answer],
        stop: WardensStop,
        turn: PlacingTurn,
    ) -> None:
        if type(by) is not Actor or by.kind is not ActorKind.INSTANCE:
            raise ValueError("an instance puts its Change Manager's credential back")
        self._by = by
        self._store, self._works, self._stop = store, works, stop
        self._place, self._container, self._taken = place, container, taken
        self._turn = turn

    def run(self) -> PutBackAnswer:
        with self._turn.for_a_put_back() as its_turn:
            if not its_turn or self._may_be_rotating():
                return PutBackAnswer.ROTATING
            held = read(self._store, self._store.client, CHANGE_MANAGER_CREDENTIAL)
            if held.answer is not Read.THE_VALUE or held.value is None:
                return PutBackAnswer.NO_VALUE
            if read_stop(self._stop, Stage.RELEASE).switch is not Switch.CLEAR:
                return PutBackAnswer.HELD
            return self._placed(held.value)

    def _placed(self, value: SecretValue) -> PutBackAnswer:
        try:
            placed = self._place(self._container, CREDENTIAL_FILE.name, value)
        except Exception as error:
            # It may have been asked for before it raised, so it's one with no answer. Its type
            # alone is logged, since its text can hold the value.
            self._asked(PlaceAnswer(Place.COULDNT_CHECK, reason=type(error).__name__))
            raise
        self._asked(placed)
        if placed.answer is not Place.PLACED:
            return _NOT_PLACED[placed.answer]
        checked = self._taken()
        log = LOG.info if checked is Answer.PASSED else LOG.warning
        log(
            "change manager's credential was checked once it was placed again",
            secret=CHANGE_MANAGER_CREDENTIAL,
            answer=checked.value,
        )
        return _CHECKED[checked]

    def _asked(self, placed: PlaceAnswer) -> None:
        if placed.answer is Place.COULDNT_CHECK:
            self._turn.unanswered()
        log = LOG.info if placed.answer is Place.PLACED else LOG.warning
        log(
            "the landlord was asked to place change manager's credential again",
            secret=CHANGE_MANAGER_CREDENTIAL,
            by=self._by.name,
            by_kind=self._by.kind.value,
            answer=placed.answer.value,
            refusal=None if placed.refusal is None else placed.refusal.value,
            reason=placed.reason,
        )

    def _may_be_rotating(self) -> bool:
        try:
            for its in self._works.gists(ROTATING).values():
                if isinstance(its, UnreadWork):
                    raise its.error
                if its is not None and its.may_be_switching(CHANGE_MANAGER_CREDENTIAL):
                    return True
            return False
        except Exception as error:
            # Not swallowed: logged by its type, since its text can hold a secret. A record that
            # can't be read may hold a rotation under way.
            LOG.warning(
                "the record couldn't be read for a rotation under way", error=type(error).__name__
            )
            return True
