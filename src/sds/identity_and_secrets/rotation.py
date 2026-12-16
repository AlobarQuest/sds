"""A rotation of a secret SDS makes for itself, in place, by the secret store module (house rules 1
and 2; the Warden, 2026-12-03, "A rotation changes the credential in place"; D-168).

The first secret it rotates is Change Manager's credential (`CHANGE_MANAGER_CREDENTIAL`): the
instance makes it, keeps it in SDS's own project for the client, places it in Change Manager's
container through the landlord's place ask, and takes it on its paths for Change Manager (D-129).
Change Manager reads it at each call, so it rotates without a restart.

Each step is one method, asked by one stage, and each can be asked again without harm (rule 21):

- `make` (Make): generates the new value and holds it in the work's temporary secret, made or found
  by the work and the secret's name. Nothing live changes. Done gives the temporary secret's ID.
- `check` (Verify): what can be checked beforehand. The store holds both values, and they differ;
  SDS can change the secret, by writing its own value back into it, which changes nothing; and the
  instance takes the new value beside the old one, which it lists both of from here until the
  switch.
- `switch` (Release): places the new value in Change Manager, then checks at once (rule 16) that
  Change Manager is healthy, that the new value opens the instance's paths, and, once the instance
  lists the new value alone, that the old one is refused. Any check that fails or couldn't check
  puts the old value back and is failed, naming which (house rule 6); couldn't check is never
  passed. An old value that can't be put back leaves both listed, so Change Manager works with
  either, and gives `NOT_PUT_BACK`. Once the checks pass, the two values swap: the secret holds the
  new one, then the temporary the old. A switch asked again after the secret took the new value
  finds the two equal and is done.
- `confirm` (Watch and report): Change Manager's health, read again after the set time.
- `delete` (Watch and report): lists the secret's value alone on the instance's paths, then deletes
  the temporary secret. The call names it before (rule 25). A temporary already gone is done.

A secret's value goes from the store to what uses it: the landlord's place ask, the store's write,
and the instance's listing, which holds fingerprints (rule 23). No answer, reason, or `repr` holds
one; nothing here logs.
"""

import secrets
from collections.abc import Callable
from typing import Final

from sds.change_manager.run import CREDENTIAL_FILE
from sds.checks.result import Answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.landlord_place import Place, PlaceAnswer
from sds.identity_and_secrets.rotation_call import Outcome, StepAnswer, Why, done, not_done
from sds.identity_and_secrets.store import (
    Create,
    Delete,
    Read,
    SecretStore,
    SecretWriter,
    TemporaryRead,
    TemporarySecrets,
    Write,
    create_temporary,
    delete_temporary,
    read,
    read_temporary,
    write,
    write_temporary,
)
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client
from sds.modules.health.answers import HealthAnswer

# The store's name for Change Manager's credential, in SDS's own project for the client.
CHANGE_MANAGER_CREDENTIAL: Final = "change_manager_credential"
# Each secret SDS rotates, by the store's name, with the name its placed file has (D-168).
ROTATED: Final = {CHANGE_MANAGER_CREDENTIAL: CREDENTIAL_FILE.name}
# The new value's randomness, in bytes, before it's written as URL-safe text.
NEW_VALUE_BYTES: Final = 32

type Places = Callable[[str, str, SecretValue], PlaceAnswer]
type Opens = Callable[[SecretValue], Answer]


def generated() -> SecretValue:
    return SecretValue(secrets.token_urlsafe(NEW_VALUE_BYTES))


class Rotation:
    """`place` is the landlord's place ask, for Change Manager's container the landlord names
    `container`. `accepted` is the instance's listing of Change Manager's credential, and `opens`
    asks the instance's paths whether a value opens them: passed, failed, or couldn't check.
    `health` reads Change Manager's health. `new_value` generates a new value."""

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
        health: Callable[[], HealthAnswer],
        new_value: Callable[[], SecretValue] = generated,
    ) -> None:
        if type(accepted) is not ChangeManagerCredential:
            raise ValueError("a rotation lists Change Manager's credential on the instance's paths")
        self.client = client
        self._store, self._writer, self._temporaries = store, writer, temporaries
        self._place, self._container = place, container
        self._accepted, self._opens, self._health = accepted, opens, health
        self._new_value = new_value

    def make(self, work: str, secret: str) -> StepAnswer:
        _check_rotated(secret)
        answer = create_temporary(self._temporaries, self.client, work, secret, self._new_value())
        if answer.answer is Create.CREATED:
            return done(answer.secret_id)
        if answer.answer is Create.REFUSED:
            return not_done(Outcome.REFUSED, Why.STORE_REFUSED)
        return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)

    def check(self, work: str, secret: str, temporary: str) -> StepAnswer:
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

    def switch(self, work: str, secret: str, temporary: str) -> StepAnswer:
        values = self._both(work, secret, temporary)
        if isinstance(values, StepAnswer):
            return values
        old, new = values
        if old == new:
            # The secret took the new value on an earlier ask: the switch is done.
            self._accepted.relist([new.fingerprint])
            return done()
        self._accepted.relist([old.fingerprint, new.fingerprint])
        placed = self._place(self._container, ROTATED[secret], new)
        if placed.answer is Place.REFUSED:
            # Nothing was placed: only the listing is put back.
            self._accepted.relist([old.fingerprint])
            return not_done(Outcome.FAILED, Why.PLACE_REFUSED)
        if placed.answer is not Place.PLACED:
            return self._put_back(secret, old, new, Why.PLACE_COULDNT_CHECK)
        failed = self._checked_at_once(old, new)
        if failed is not None:
            return self._put_back(secret, old, new, failed)
        return self._swapped(work, secret, temporary, old, new)

    def confirm(self, secret: str) -> StepAnswer:
        _check_rotated(secret)
        health = self._health()
        if health.answer is Answer.PASSED:
            return done()
        if health.answer is Answer.FAILED:
            return not_done(Outcome.FAILED, Why.NOT_HEALTHY)
        return not_done(Outcome.COULDNT_CHECK, Why.HEALTH_COULDNT_CHECK)

    def delete(self, work: str, secret: str, temporary: str) -> StepAnswer:
        _check_rotated(secret)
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

    def _both(
        self, work: str, secret: str, temporary: str
    ) -> tuple[SecretValue, SecretValue] | StepAnswer:
        """The secret's value and its temporary's, or the answer when the store doesn't give both."""
        _check_rotated(secret)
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
        for value, expected, why in (
            (new, Answer.PASSED, Why.NEW_REFUSED),
            (old, Answer.FAILED, Why.OLD_OPENS),
        ):
            opened = self._opens(value)
            if opened is Answer.COULDNT_CHECK:
                return Why.PATHS_COULDNT_CHECK
            if opened is not expected:
                return why
        return None

    def _put_back(self, secret: str, old: SecretValue, new: SecretValue, why: Why) -> StepAnswer:
        """The old value placed again and listed alone: failed, naming `why`. When it can't be
        placed, both stay listed, so Change Manager works with whichever it holds."""
        placed = self._place(self._container, ROTATED[secret], old)
        if placed.answer is not Place.PLACED:
            self._accepted.relist([old.fingerprint, new.fingerprint])
            return not_done(Outcome.NOT_PUT_BACK, why)
        self._accepted.relist([old.fingerprint])
        return not_done(Outcome.FAILED, why)

    def _swapped(
        self, work: str, secret: str, temporary: str, old: SecretValue, new: SecretValue
    ) -> StepAnswer:
        """The secret takes the new value, then the temporary the old one. The new value is live
        and checked by now, so a write that doesn't land leaves it live and asks again: a store
        that refuses is couldn't check too, since putting the old value back would undo a switch
        that passed its checks."""
        if write(self._writer, self.client, secret, new).answer is not Write.WRITTEN:
            return not_done(Outcome.COULDNT_CHECK, Why.MAIN_NOT_WRITTEN)
        kept = write_temporary(self._temporaries, self.client, work, secret, temporary, old)
        if kept.answer is not Write.WRITTEN:
            return not_done(Outcome.COULDNT_CHECK, Why.TEMPORARY_NOT_WRITTEN)
        return done()


def _check_rotated(secret: str) -> None:
    if secret not in ROTATED:
        raise ValueError("SDS rotates only the secrets it makes for itself that it names")
