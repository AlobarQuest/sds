"""A rotation of a secret SDS makes for itself, in place, by the secret store module (house rules 1
and 2; the Warden, 2026-12-03, "A rotation changes the credential in place"; D-168).

The secret it rotates is Change Manager's credential (`CHANGE_MANAGER_CREDENTIAL`): the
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
  Release asks for it once a round, before any switch, so a retry never makes a second copy.
- `switch` (Release): places the new value in Change Manager, then checks at once (rule 16) that
  Change Manager is healthy, and, once the instance lists the new value alone, that the value
  Change Manager holds now opens the instance's paths, which Change Manager's own check finds by
  calling them, and that the old one is refused. The landlord's word that it placed the value is
  never taken for Change Manager having it. Any check that fails or couldn't check
  puts the old value back and is failed, naming which (house rule 6); couldn't check is never
  passed. The old value is back only once Change Manager's own check passes with it listed alone;
  one that isn't known to be back leaves both listed, so Change Manager works with either, and
  gives `NOT_PUT_BACK`. Once the
  checks pass, Release swaps the two values (below), so the secret holds the new value and the
  temporary the old.
- `confirm` (Watch and report): Change Manager's health, read again after the set time.
- `delete` (Watch and report): lists the secret's value alone on the instance's paths, then deletes
  the temporary secret. The call names it before (rule 25). A temporary already gone is done.
- `delete_kept` (Watch and report): lists the secret's value alone, as the delete does, then deletes
  the old value's copy, named before as the temporary is.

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
both with no copy of another value, or whose secret holds neither of the two the record names, gives
`NOT_PUT_BACK` and places nothing, so it comes to the Warden.

A temporary secret that's gone fails the round at the switch, and Make makes another new value. An
earlier ask may have placed the new value, and written it into the secret, so the old value, from
the secret or its copy, is put back in both first. The keep needs only the old value, so it's done
without the temporary, and leaves the placing to the switch, which has the turn for it.

A secret's value goes from the store to what uses it: the landlord's place ask, the store's write,
and the instance's listing, which holds fingerprints (rule 23). No answer, reason, or `repr` holds
one; nothing here logs.
"""

from collections.abc import Callable
from typing import Final

from sds.change_manager.places import CREDENTIAL_FILE
from sds.checks.result import Answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL
from sds.identity_and_secrets.landlord_place import Place, PlaceAnswer
from sds.identity_and_secrets.rotation_call import Outcome, StepAnswer, Why, done, not_done
from sds.identity_and_secrets.rotation_values import (
    KEPT_NOWHERE,
    RotatedValues,
    check_rotated,
    new_text,
)
from sds.identity_and_secrets.store import (
    Read,
    SecretStore,
    SecretWriter,
    TemporarySecrets,
    read,
)
from sds.identity_and_secrets.values import Fingerprint, SecretValue
from sds.members_and_directives.people import Client
from sds.modules.health.answers import HealthAnswer

# The name each secret this places has as a placed file (D-168).
PLACED_AS: Final = {CHANGE_MANAGER_CREDENTIAL: CREDENTIAL_FILE.name}

type Places = Callable[[str, str, SecretValue], PlaceAnswer]
type Opens = Callable[[SecretValue], Answer]
type Taken = Callable[[], Answer]


class Rotation(RotatedValues):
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
        new_value: Callable[[], SecretValue] = new_text,
    ) -> None:
        if type(accepted) is not ChangeManagerCredential:
            raise ValueError("a rotation lists Change Manager's credential on the instance's paths")
        super().__init__(client, store, writer, temporaries, new_value)
        self._place, self._container = place, container
        self._accepted, self._opens, self._health = accepted, opens, health
        self._taken = taken

    def check(self, work: str, secret: str, temporary: str) -> StepAnswer:
        check_rotated(secret)
        both = self._both(work, secret, temporary)
        if isinstance(both, StepAnswer):
            return both
        old, new = both
        unchanged = self._written_back(secret, old)
        if unchanged is not None:
            return unchanged
        self._accepted.relist([old.fingerprint, new.fingerprint])
        for value in (old, new):
            opened = self._opens(value)
            if opened is Answer.COULDNT_CHECK:
                return not_done(Outcome.COULDNT_CHECK, Why.PATHS_COULDNT_CHECK)
            if opened is not Answer.PASSED:
                return not_done(Outcome.FAILED, Why.CANT_TAKE_BOTH)
        return done()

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
        copy, and `old` the old value's fingerprint, from the keep's. While the old value isn't
        known to be back, both stay listed, so Change Manager works with whichever it holds."""
        check_rotated(secret)
        answer = self._switched(work, secret, temporary, kept, (made, old))
        if answer.outcome is Outcome.NOT_PUT_BACK:
            self._accepted.relist({old, made})
        return answer

    def _switched(
        self,
        work: str,
        secret: str,
        temporary: str,
        kept: str,
        values: tuple[Fingerprint, Fingerprint],
    ) -> StepAnswer:
        made, old = values
        main = self._main(secret)
        if isinstance(main, StepAnswer):
            return main
        held = self._temporary(work, secret, temporary)
        if isinstance(held, StepAnswer):
            if held.outcome is not Outcome.FAILED:
                return held
            return self._without_the_temporary(work, secret, main, kept, values)
        if main.fingerprint == made and held.fingerprint == made:
            return self._finished(work, secret, temporary, kept, values)
        if main.fingerprint not in values or made not in (main.fingerprint, held.fingerprint):
            return KEPT_NOWHERE
        if main.fingerprint == made:
            # The swap was done on an earlier ask: the secret holds the new value, the temporary
            # the old.
            self._accepted.relist([main.fingerprint])
            return done()
        self._accepted.relist([main.fingerprint, held.fingerprint])
        placed = self._place(self._container, PLACED_AS[secret], held)
        if placed.answer is not Place.PLACED:
            # A refused place placed nothing now, but an earlier ask may have placed the new value
            # and not written the secret, so the old value is placed again either way.
            why = Why.PLACE_REFUSED if placed.answer is Place.REFUSED else Why.PLACE_COULDNT_CHECK
            return self._put_back(secret, main, made, why)
        failed = self._checked_at_once(main, held)
        if failed is not None:
            return self._put_back(secret, main, made, failed)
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
        return self._deleted(work, secret, temporary)

    def delete_kept(self, work: str, secret: str, kept: str) -> StepAnswer:
        """The rotation's last step: a restart since the temporary was deleted may have listed the
        old value from this copy, so the secret's value is listed alone again."""
        check_rotated(secret)
        main = self._main(secret)
        if isinstance(main, StepAnswer):
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        self._accepted.relist([main.fingerprint])
        return self._copy_deleted(work, secret, kept)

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
        kept_aside = self._kept_aside(work, secret, kept, old)
        if isinstance(kept_aside, StepAnswer):
            return kept_aside
        self._accepted.relist([made])
        if not self._held(work, secret, temporary, kept_aside):
            return not_done(Outcome.COULDNT_CHECK, Why.TEMPORARY_NOT_WRITTEN)
        return done()

    def _without_the_temporary(
        self,
        work: str,
        secret: str,
        main: SecretValue,
        kept: str,
        values: tuple[Fingerprint, Fingerprint],
    ) -> StepAnswer:
        """The switch, when the temporary secret is gone: an earlier ask may have placed the new
        value, and written it into the secret too, so the old value goes back to both, from the
        secret or from its copy. Failed once it's back, and Make then makes another new value."""
        made, old = values
        if main.fingerprint not in values:
            return KEPT_NOWHERE
        value = main if main.fingerprint == old else self._kept_aside(work, secret, kept, old)
        if isinstance(value, StepAnswer):
            return value
        answer = self._put_back(secret, value, made, Why.NO_TEMPORARY_VALUE)
        back = answer.outcome is Outcome.FAILED
        if back and main != value and not self._holds(secret, value):
            return not_done(Outcome.NOT_PUT_BACK, Why.NO_TEMPORARY_VALUE)
        return answer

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

    def _put_back(self, secret: str, old: SecretValue, made: Fingerprint, why: Why) -> StepAnswer:
        """The old value placed again and listed alone: failed, naming `why`, once Change Manager's
        own check passes then. Until it does, the old value isn't known to be back."""
        self._accepted.relist([old.fingerprint, made])
        placed = self._place(self._container, PLACED_AS[secret], old)
        if placed.answer is Place.PLACED:
            self._accepted.relist([old.fingerprint])
            if self._taken() is Answer.PASSED:
                return not_done(Outcome.FAILED, why)
        return not_done(Outcome.NOT_PUT_BACK, why)
