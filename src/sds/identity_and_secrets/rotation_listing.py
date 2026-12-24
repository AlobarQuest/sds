"""What the instance lists as Change Manager's credential, by its record (HQ decision D-129; rules
16, 21, and 23).

A rotation changes the listing in place as it goes (`rotation`), and a new process has none of that
in memory. So `listed_by_the_record` works it out again. With no rotation of the secret under way,
it's the secret's value alone, so an old value is refused once its rotation ends. While one hasn't
ended, Change Manager may hold either of its values, so it's both: the values the secret, the
temporary secret, and the old value's copy hold, whose IDs the record names. A value there that the
record doesn't name isn't one of the rotation's, and isn't listed. When the last switch left it
unknown which value Change Manager holds, both fingerprints the record names are listed, even one
whose value the store has lost: Change Manager may be the only one that still holds it.

A record or a store that can't be read raises `CredentialUnreadError`, as couldn't check. It's never
taken as no rotation.

`ListingInTurn` keeps a running instance's listing to that, as `sds.instance.credential_lane` asks
it to at each of its runs. Its first run lists as the start did, since the process that ran before
may have moved the rotation on after this one's start. After that it leaves the listing to a
rotation whose switch is running, or was last answered done or failed, since those checks chose
what's listed. Otherwise it lists again, so nothing an earlier rotation left there, or took away,
stays so. It has the placing turn meanwhile, so it never lists under a switch's checks.

Nothing here logs or raises a value, or a fingerprint of one.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Final, Protocol

import structlog

from sds.checks.result import Answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL
from sds.identity_and_secrets.machine_callers import MOST_FOR_ONE_ACTOR
from sds.identity_and_secrets.placing_turn import PlacingTurn
from sds.identity_and_secrets.rotation_record import (
    ROTATING,
    is_under_way,
    keep_done,
    new_value_made,
    switch_asked_at,
    switch_left_unsure,
    switch_may_be_running,
    temporary_made,
)
from sds.identity_and_secrets.rotation_values import check_kept, check_rotated, kept_of
from sds.identity_and_secrets.store import (
    Read,
    SecretStore,
    TemporaryRead,
    TemporaryReadAnswer,
    TemporarySecrets,
    read,
    read_temporary,
)
from sds.identity_and_secrets.values import Fingerprint
from sds.intake.rotation import names_a_rotation
from sds.orchestrator.entries import Entry
from sds.record.work_list import Gist, UnreadWork

LOG = structlog.get_logger(__name__)

_NEVER: Final = datetime.min.replace(tzinfo=UTC)


class CredentialUnreadError(Exception):
    """What a secret's listing is read from couldn't be read: `secret` is the secret's name, `why`
    is in fixed words or a store's reason, never a value, and `answer` is failed for a secret that
    isn't there and couldn't check for the rest."""

    def __init__(self, secret: str, why: str, answer: Answer = Answer.COULDNT_CHECK) -> None:
        super().__init__(f"{secret} couldn't be read: {why}")
        self.secret = secret
        self.why = why
        self.answer = answer


class ReadsWorks(Protocol):
    def gists[T](
        self, gist: Gist[T], named: Callable[[str], bool] | None = None
    ) -> Mapping[str, T | UnreadWork]: ...

    def entries(self, work: str) -> Sequence[Entry]: ...


def listed_by_the_record(
    works: ReadsWorks, store: SecretStore, temporaries: TemporarySecrets
) -> tuple[Fingerprint, ...]:
    """The fingerprints of the values to list: one, or a rotation's old and new ones."""
    return _listed(_under_way(works), store, temporaries)


class ListingInTurn:
    """`credential` is the instance's listing, and `turn` the one a rotation's switch takes."""

    def __init__(
        self,
        credential: ChangeManagerCredential,
        works: ReadsWorks,
        store: SecretStore,
        temporaries: TemporarySecrets,
        turn: PlacingTurn,
    ) -> None:
        self._credential = credential
        self._works, self._store, self._temporaries = works, store, temporaries
        self._turn = turn
        self._listed_once = False

    def run(self) -> Answer:
        """Passed once the listing is as the record says, or a rotation's to keep; otherwise
        couldn't check, with the listing left as it was."""
        with self._turn.for_a_put_back() as its_turn:
            if not its_turn:
                return Answer.PASSED
            try:
                rotation = _under_way(self._works)
                if not self._listed_once or not _is_its_steps(rotation):
                    listed = _listed(rotation, self._store, self._temporaries)
                    self._credential.relist(listed)
            except CredentialUnreadError as unread:
                LOG.warning(
                    "change manager's credential couldn't be listed again",
                    secret=unread.secret,
                    why=unread.why,
                )
                return Answer.COULDNT_CHECK
        self._listed_once = True
        return Answer.PASSED


def _under_way(works: ReadsWorks) -> tuple[str, Sequence[Entry]] | None:
    """The rotation of the credential that hasn't ended, with its entries. A closed one can still be
    on its way to its end when the next starts: the one that asked for its switch last is the one
    whose values Change Manager may hold. With none that did, it's the one that made a value: any
    other waits its turn (`sds.orchestrator.beside_a_rotation`)."""
    try:
        found: list[tuple[str, Sequence[Entry]]] = []
        for work, its in works.gists(ROTATING, names_a_rotation).items():
            if isinstance(its, UnreadWork):
                raise its.error
            if its is None or not its.under_way:
                continue
            entries = tuple(works.entries(work))
            if is_under_way(work, entries, CHANGE_MANAGER_CREDENTIAL):
                found.append((work, entries))
    except Exception as error:
        # Not swallowed: raised as couldn't check, naming the error's type alone, since its text can
        # hold an entry's.
        why = f"the record couldn't be read for a rotation of it: {type(error).__name__}"
        raise CredentialUnreadError(CHANGE_MANAGER_CREDENTIAL, why) from None

    def turn(each: tuple[str, Sequence[Entry]]) -> tuple[datetime, bool]:
        return switch_asked_at(each[1]) or _NEVER, new_value_made(*each) is not None

    return max(found, key=turn, default=None)


def _is_its_steps(rotation: tuple[str, Sequence[Entry]] | None) -> bool:
    """Whether the rotation's switch chose what's listed, or may be choosing it."""
    if rotation is None or switch_asked_at(rotation[1]) is None:
        return False
    return switch_may_be_running(*rotation) or not switch_left_unsure(*rotation)


def _listed(
    rotation: tuple[str, Sequence[Entry]] | None,
    store: SecretStore,
    temporaries: TemporarySecrets,
) -> tuple[Fingerprint, ...]:
    main = _main(store)
    if rotation is None:
        return (main,)
    work, entries = rotation
    keep = keep_done(work, entries)
    old, new = None if keep is None else keep.old, new_value_made(work, entries)
    named = [each for each in (old, new) if each is not None]
    held = {main, *_held_aside(work, entries, temporaries)}
    if switch_left_unsure(work, entries):
        held.update(named)
    listed = [each for each in named if each in held]
    if main not in listed and len(listed) < MOST_FOR_ONE_ACTOR:
        listed.append(main)
    return tuple(listed)


def _main(store: SecretStore) -> Fingerprint:
    main = read(store, store.client, CHANGE_MANAGER_CREDENTIAL)
    if main.answer is Read.NOT_THERE:
        raise CredentialUnreadError(CHANGE_MANAGER_CREDENTIAL, main.answer.value, Answer.FAILED)
    if main.value is None:
        raise CredentialUnreadError(CHANGE_MANAGER_CREDENTIAL, main.reason)
    return main.value.fingerprint


def _held_aside(
    work: str, entries: Sequence[Entry], temporaries: TemporarySecrets
) -> set[Fingerprint]:
    """What the temporary secret and the old value's copy hold, of those the record names. One
    that's gone holds nothing."""
    temporary, keep = temporary_made(work, entries), keep_done(work, entries)
    answers: list[TemporaryReadAnswer] = []
    if temporary is not None:
        answers.append(_temporary(temporaries, work, CHANGE_MANAGER_CREDENTIAL, temporary))
    if keep is not None and keep.kept is not None:
        kept = kept_of(CHANGE_MANAGER_CREDENTIAL)
        answers.append(_copy(temporaries, work, kept, keep.kept))
    for answer in answers:
        if answer.answer is TemporaryRead.COULDNT_CHECK:
            raise CredentialUnreadError(answer.name, answer.reason)
    return {answer.value.fingerprint for answer in answers if answer.value is not None}


def _temporary(
    temporaries: TemporarySecrets, work: str, secret: str, temporary: str
) -> TemporaryReadAnswer:
    check_rotated(secret)
    return read_temporary(temporaries, temporaries.client, work, secret, temporary)


def _copy(temporaries: TemporarySecrets, work: str, kept: str, copy: str) -> TemporaryReadAnswer:
    check_kept(kept)
    return read_temporary(temporaries, temporaries.client, work, kept, copy)
