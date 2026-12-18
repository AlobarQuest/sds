"""A rotation of a secret SDS makes for itself, in place, by the secret store module (house rules 1
and 2; the Warden, 2026-12-03, "A rotation changes the credential in place"; D-168).

The first secret it rotates is Change Manager's credential (`CHANGE_MANAGER_CREDENTIAL`): the
instance makes it, keeps it in SDS's own project for the client, places it in Change Manager's
container through the landlord's place ask, and takes it on its paths for Change Manager (D-129).
Change Manager reads it at each call, so it rotates without a restart.

Each step is one method, asked by one stage, and each can be asked again without harm (rule 21):

- `make` (Make): generates the new value and holds it in the work's temporary secret, made or found
  by the work and the secret's name. Nothing live changes. Done gives the temporary secret's ID and
  the new value's fingerprint, which the switch is asked with.
- `check` (Verify): what can be checked beforehand. The store holds both values, and they differ;
  SDS can change the secret, by writing its own value back into it, which changes nothing; and the
  instance takes the new value beside the old one, which it lists both of from here until the
  switch.
- `keep` (Release, before the switch): keeps a copy of the old value in a temporary secret of its
  own (`KEPT`), made or found by the work and the copy's name. Its done gives the copy's ID and the
  old and new values' fingerprints, which the record keeps, so the swap is named in the record
  before its first write. The old value is whichever of the two the store holds isn't the new one.
- `switch` (Release): places the new value in Change Manager, then checks at once (rule 16) that
  Change Manager is healthy, and, once the instance lists the new value alone, that the value
  Change Manager holds now opens the instance's paths, which Change Manager's own check finds by
  calling them, and that the old one is refused. The landlord's word that it placed the value is
  never taken for Change Manager having it. Any check that fails or couldn't check
  puts the old value back and is failed, naming which (house rule 6); couldn't check is never
  passed. Both are listed while the old value is placed again, and one that can't be put back
  leaves both listed, so Change Manager works with either, and gives `NOT_PUT_BACK`. Once the
  checks pass, Release swaps the two values (below), so the secret holds the new value and the
  temporary the old.
- `confirm` (Watch and report): Change Manager's health, read again after the set time.
- `delete` (Watch and report): lists the secret's value alone on the instance's paths, then deletes
  the temporary secret. The call names it before (rule 25). A temporary already gone is done.
- `delete_kept` (Watch and report): deletes the old value's copy, named before as the temporary is.

The swap writes the secret first, then the temporary, and reads each back, so a write whose answer
was lost still counts when it landed. A temporary that didn't take the old value is put back to the
new one, and then the secret to the old, so a failed swap leaves the two as they stood, and couldn't
check asks again. Written in this order, the new value, which is live, is never held in neither,
and only failures in a row (the temporary's write, then putting the two back) leave the old value
kept nowhere but the copy. The switch knows the new value by the fingerprint it's asked with, never
by where it's held: the secret holding it means the swap's first write landed, and the temporary
holding the other value then means the swap is done, so a switch asked again never switches back.
A store that holds the new value in both means the instance stopped between the two writes: the
switch finishes the swap from the copy, so no value is lost. One that holds it in neither, or in
both with no copy of another value, gives `NOT_PUT_BACK` and places nothing, so it comes to the
Warden.

A secret's value goes from the store to what uses it: the landlord's place ask, the store's write,
and the instance's listing, which holds fingerprints (rule 23). No answer, reason, or `repr` holds
one; nothing here logs.
"""

import secrets
from collections.abc import Callable
from typing import Final

from sds.change_manager.places import CREDENTIAL_FILE
from sds.checks.result import Answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.inventory import (
    CHANGE_MANAGER_CREDENTIAL,
    CHANGE_MANAGER_CREDENTIAL_KEPT,
    INVENTORY,
    Reached,
)
from sds.identity_and_secrets.landlord_place import Place, PlaceAnswer
from sds.identity_and_secrets.rotation_call import Outcome, StepAnswer, Why, done, not_done
from sds.identity_and_secrets.store import (
    Create,
    CreateAnswer,
    Delete,
    DeleteAnswer,
    Read,
    SecretStore,
    SecretWriter,
    TemporaryRead,
    TemporaryReadAnswer,
    TemporarySecrets,
    Write,
    create_temporary,
    delete_temporary,
    read,
    read_temporary,
    write,
    write_temporary,
)
from sds.identity_and_secrets.values import Fingerprint, SecretValue
from sds.members_and_directives.people import Client
from sds.modules.health.answers import HealthAnswer

# Each secret SDS rotates, by the store's name, with the name its placed file has (D-168).
ROTATED: Final = {CHANGE_MANAGER_CREDENTIAL: CREDENTIAL_FILE.name}
# Each secret SDS can't rotate: every other one the inventory names that outlasts one work. One
# reported exposed is raised to its client and the Warden until the client marks it rotated (rule
# 24; `sds.orchestrator.exposures`).
NOT_ROTATED: Final = frozenset(
    secret.name
    for secret in INVENTORY
    if secret.name not in ROTATED and secret.reached is not Reached.TEMPORARY
)
# Each copy of an old value a swap keeps, by its temporary secret's name, with the secret it copies.
KEPT: Final = {CHANGE_MANAGER_CREDENTIAL_KEPT: CHANGE_MANAGER_CREDENTIAL}
# The new value's randomness, in bytes, before it's written as URL-safe text.
NEW_VALUE_BYTES: Final = 32

type Places = Callable[[str, str, SecretValue], PlaceAnswer]
type Opens = Callable[[SecretValue], Answer]
type Taken = Callable[[], Answer]


def generated() -> SecretValue:
    return SecretValue(secrets.token_urlsafe(NEW_VALUE_BYTES))


class Rotation:
    """`place` is the landlord's place ask, for Change Manager's container the landlord names
    `container`. `accepted` is the instance's listing of Change Manager's credential, and `opens`
    asks the instance's paths whether a value opens them: passed, failed, or couldn't check.
    `taken` asks Change Manager whether the value it holds now opens the instance's paths, with the
    same three answers. `health` reads Change Manager's health. `new_value` generates a new
    value."""

    def __init__(
        self,
        *,
        client: Client,
        store: SecretStore,
        writer: SecretWriter,
        temporaries: TemporarySecrets,
        place: Places,
        container: str,
        accepted: ChangeManagerCredential,
        opens: Opens,
        taken: Taken,
        health: Callable[[], HealthAnswer],
        new_value: Callable[[], SecretValue] = generated,
    ) -> None:
        if type(accepted) is not ChangeManagerCredential:
            raise ValueError("a rotation lists Change Manager's credential on the instance's paths")
        self.client = client
        self._store, self._writer, self._temporaries = store, writer, temporaries
        self._place, self._container = place, container
        self._accepted, self._opens, self._health = accepted, opens, health
        self._taken = taken
        self._new_value = new_value

    def make(self, work: str, secret: str) -> StepAnswer:
        check_rotated(secret)
        value = self._new_value()
        answer = create_temporary(self._temporaries, self.client, work, secret, value)
        if answer.answer is Create.CREATED:
            return done(answer.secret_id, value.fingerprint)
        if answer.answer is Create.REFUSED:
            return not_done(Outcome.REFUSED, Why.STORE_REFUSED)
        return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)

    def check(self, work: str, secret: str, temporary: str) -> StepAnswer:
        check_rotated(secret)
        values = self._both(work, secret, temporary)
        if isinstance(values, StepAnswer):
            return values
        old, new = values
        if old == new:
            return not_done(Outcome.FAILED, Why.THE_SAME_VALUE)
        written = write(self._writer, self.client, secret, old)
        if written.answer is Write.REFUSED:
            return not_done(Outcome.FAILED, Why.CANT_CHANGE)
        if written.answer is not Write.WRITTEN:
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        self._accepted.relist([old.fingerprint, new.fingerprint])
        for value in (old, new):
            opened = self._opens(value)
            if opened is Answer.COULDNT_CHECK:
                return not_done(Outcome.COULDNT_CHECK, Why.PATHS_COULDNT_CHECK)
            if opened is not Answer.PASSED:
                return not_done(Outcome.FAILED, Why.CANT_TAKE_BOTH)
        return done()

    def keep(self, work: str, secret: str, temporary: str, made: Fingerprint) -> StepAnswer:
        """`made` is the new value's fingerprint, from Make's reply."""
        values = self._both(work, secret, temporary)
        if isinstance(values, StepAnswer):
            return values
        main, held = values
        old = main if main.fingerprint != made else held
        if old.fingerprint == made:
            return not_done(Outcome.NOT_PUT_BACK, Why.A_VALUE_KEPT_NOWHERE)
        answer = self._copy(work, kept_of(secret), old)
        if answer.answer is Create.CREATED:
            return done(new=made, kept=answer.secret_id, old=old.fingerprint)
        if answer.answer is Create.REFUSED:
            return not_done(Outcome.REFUSED, Why.STORE_REFUSED)
        return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)

    def switch(
        self,
        work: str,
        secret: str,
        temporary: str,
        made: Fingerprint,
        kept: str,
        old: Fingerprint,
    ) -> StepAnswer:
        """`made` is the new value's fingerprint, from Make's reply; `kept` is the old value's
        copy, and `old` the old value's fingerprint, from the keep's."""
        values = self._both(work, secret, temporary)
        if isinstance(values, StepAnswer):
            return values
        main, held = values
        if main.fingerprint == made and held.fingerprint == made:
            return self._finished(work, secret, temporary, kept, (made, old))
        if main.fingerprint != made and held.fingerprint != made:
            return not_done(Outcome.NOT_PUT_BACK, Why.A_VALUE_KEPT_NOWHERE)
        if main.fingerprint == made:
            # The swap was done on an earlier ask: the secret holds the new value, the temporary
            # the old.
            self._accepted.relist([main.fingerprint])
            return done()
        self._accepted.relist([main.fingerprint, held.fingerprint])
        placed = self._place(self._container, ROTATED[secret], held)
        if placed.answer is not Place.PLACED:
            # A refused place placed nothing now, but an earlier ask may have placed the new value
            # and not written the secret, so the old value is placed again either way.
            why = Why.PLACE_REFUSED if placed.answer is Place.REFUSED else Why.PLACE_COULDNT_CHECK
            return self._put_back(secret, main, held, why)
        failed = self._checked_at_once(main, held)
        if failed is not None:
            return self._put_back(secret, main, held, failed)
        return self._swapped(work, secret, temporary, main, held)

    def confirm(self, secret: str) -> StepAnswer:
        check_rotated(secret)
        health = self._health()
        if health.answer is Answer.PASSED:
            return done()
        if health.answer is Answer.FAILED:
            return not_done(Outcome.FAILED, Why.NOT_HEALTHY)
        return not_done(Outcome.COULDNT_CHECK, Why.HEALTH_COULDNT_CHECK)

    def delete(self, work: str, secret: str, temporary: str) -> StepAnswer:
        check_rotated(secret)
        main = read(self._store, self.client, secret)
        if main.answer is not Read.THE_VALUE:
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        assert main.value is not None
        self._accepted.relist([main.value.fingerprint])
        deleted = delete_temporary(self._temporaries, self.client, work, secret, temporary)
        if deleted.answer in (Delete.DELETED, Delete.NOT_THERE):
            return done()
        if deleted.answer is Delete.REFUSED:
            return not_done(Outcome.REFUSED, Why.STORE_REFUSED)
        return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)

    def delete_kept(self, work: str, secret: str, kept: str) -> StepAnswer:
        check_rotated(secret)
        deleted = self._delete_copy(work, kept_of(secret), kept)
        if deleted.answer in (Delete.DELETED, Delete.NOT_THERE):
            return done()
        if deleted.answer is Delete.REFUSED:
            return not_done(Outcome.REFUSED, Why.STORE_REFUSED)
        return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)

    def _finished(
        self,
        work: str,
        secret: str,
        temporary: str,
        kept: str,
        values: tuple[Fingerprint, Fingerprint],
    ) -> StepAnswer:
        """The swap's second write, from the old value's copy, after the instance stopped between
        the two: the secret and the temporary both hold the new value. `values` are the new and
        old values' fingerprints; a copy that isn't the old value finishes nothing."""
        made, old = values
        copy = self._copied(work, kept_of(secret), kept)
        if copy.answer is not TemporaryRead.THE_VALUE or copy.value is None:
            return not_done(Outcome.NOT_PUT_BACK, Why.A_VALUE_KEPT_NOWHERE)
        if copy.value.fingerprint != old:
            return not_done(Outcome.NOT_PUT_BACK, Why.A_VALUE_KEPT_NOWHERE)
        self._accepted.relist([made])
        if not self._held(work, secret, temporary, copy.value):
            return not_done(Outcome.COULDNT_CHECK, Why.TEMPORARY_NOT_WRITTEN)
        return done()

    def _copy(self, work: str, kept: str, value: SecretValue) -> CreateAnswer:
        check_kept(kept)
        return create_temporary(self._temporaries, self.client, work, kept, value)

    def _copied(self, work: str, kept: str, copy: str) -> TemporaryReadAnswer:
        check_kept(kept)
        return read_temporary(self._temporaries, self.client, work, kept, copy)

    def _delete_copy(self, work: str, kept: str, copy: str) -> DeleteAnswer:
        check_kept(kept)
        return delete_temporary(self._temporaries, self.client, work, kept, copy)

    def _both(
        self, work: str, secret: str, temporary: str
    ) -> tuple[SecretValue, SecretValue] | StepAnswer:
        """The secret's value and its temporary's, or the answer when the store gives less."""
        check_rotated(secret)
        main = read(self._store, self.client, secret)
        if main.answer is Read.NOT_THERE:
            return not_done(Outcome.FAILED, Why.NO_MAIN_VALUE)
        if main.answer is not Read.THE_VALUE:
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        held = read_temporary(self._temporaries, self.client, work, secret, temporary)
        if held.answer is TemporaryRead.REFUSED:
            return not_done(Outcome.FAILED, Why.NO_TEMPORARY_VALUE)
        if held.answer is not TemporaryRead.THE_VALUE:
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        assert main.value is not None and held.value is not None
        return main.value, held.value

    def _checked_at_once(self, old: SecretValue, new: SecretValue) -> Why | None:
        """Rule 16's checks, once the new value is placed: why one didn't pass, or None."""
        health = self._health()
        if health.answer is Answer.COULDNT_CHECK:
            return Why.HEALTH_COULDNT_CHECK
        if health.answer is not Answer.PASSED:
            return Why.NOT_HEALTHY
        self._accepted.relist([new.fingerprint])
        for opened, expected, why in (
            (self._taken, Answer.PASSED, Why.NEW_REFUSED),
            (lambda: self._opens(old), Answer.FAILED, Why.OLD_OPENS),
        ):
            answer = opened()
            if answer is Answer.COULDNT_CHECK:
                return Why.PATHS_COULDNT_CHECK
            if answer is not expected:
                return why
        return None

    def _put_back(self, secret: str, old: SecretValue, new: SecretValue, why: Why) -> StepAnswer:
        """The old value placed again and listed alone: failed, naming `why`. When it can't be
        placed, both stay listed, so Change Manager works with whichever it holds."""
        self._accepted.relist([old.fingerprint, new.fingerprint])
        placed = self._place(self._container, ROTATED[secret], old)
        if placed.answer is not Place.PLACED:
            return not_done(Outcome.NOT_PUT_BACK, why)
        self._accepted.relist([old.fingerprint])
        return not_done(Outcome.FAILED, why)

    def _swapped(
        self, work: str, secret: str, temporary: str, old: SecretValue, new: SecretValue
    ) -> StepAnswer:
        """The secret takes the new value, then the temporary the old. The new value is live and
        checked by now, so a write that doesn't land leaves it live and asks again: a store that
        refuses is couldn't check too, since putting the old value back in Change Manager would
        undo a switch that passed its checks."""
        if not self._holds(secret, new):
            self._holds(secret, old)
            return not_done(Outcome.COULDNT_CHECK, Why.MAIN_NOT_WRITTEN)
        if not self._held(work, secret, temporary, old):
            # The temporary is put back first: the secret takes the old value again only once the
            # temporary surely holds the new one, so the new value is never in neither.
            if self._held(work, secret, temporary, new):
                self._holds(secret, old)
            return not_done(Outcome.COULDNT_CHECK, Why.TEMPORARY_NOT_WRITTEN)
        return done()

    def _holds(self, secret: str, value: SecretValue) -> bool:
        """Writes `value` into the secret: whether the store then holds it, read back."""
        check_rotated(secret)
        write(self._writer, self.client, secret, value)
        read_back = read(self._store, self.client, secret)
        return read_back.answer is Read.THE_VALUE and read_back.value == value

    def _held(self, work: str, secret: str, temporary: str, value: SecretValue) -> bool:
        """Writes `value` into the temporary secret: whether it then holds it, read back."""
        check_rotated(secret)
        write_temporary(self._temporaries, self.client, work, secret, temporary, value)
        read_back = read_temporary(self._temporaries, self.client, work, secret, temporary)
        return read_back.answer is TemporaryRead.THE_VALUE and read_back.value == value


def check_rotated(secret: str) -> None:
    """Raises `ValueError` unless SDS rotates `secret`. The secret names check follows a name
    this holds, as the first statement of the function that asks the store with it."""
    if secret not in ROTATED:
        raise ValueError("SDS rotates only the secrets it makes for itself that it names")


def check_kept(kept: str) -> None:
    """Raises `ValueError` unless `kept` names a copy a swap keeps, as `check_rotated` does."""
    if kept not in KEPT:
        raise ValueError("a swap keeps only the copies it names")


def kept_of(secret: str) -> str:
    """The name of the copy a swap of `secret` keeps its old value in."""
    return next(kept for kept, copied in KEPT.items() if copied == secret)
