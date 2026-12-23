"""The rotation of the record's password, the one the instance's own database role signs in with, in
place, through the landlord's ask (`landlord_role_password`; house rules 1 and 2; rules 16, 21, 23).

It has the steps every rotation has (`rotation`, `rotation_values`), and differs in what uses the
secret: the role has one password at a time, so nothing takes both values, and the record that holds
the rotation is behind the password that changes. So:

- `check` (Verify) shows the secret's value signs in, and that the landlord can change it, by
  having it set to what it is, which changes nothing. When the secret's value is refused, as after a
  switch that a person ended, the value set aside in the store that does sign in is written into the
  secret first.
- `switch` (Release) asks the landlord for the new value only when it doesn't sign in already, so
  one asked again after a restart goes on from whichever value the role has. Then the new value has
  to sign in and the old one be refused, before the store's two values are swapped. The new value is
  in the temporary secret before the role changes, and until the swap is done a new connection finds
  it there (`sds.record.connects`), so no moment leaves the role with a password that's nowhere, or
  the instance without its record.
- A landlord that couldn't check may still change the role, so that's asked again, and never taken
  for the old value being back. A check that fails has the old value put back: back only once the
  landlord says it changed and the old value signs in.
- Nothing set aside is deleted until the secret's own value signs in.

Sessions that are already open stay open: PostgreSQL asks for a password only as one starts.

No answer, reason, or `repr` holds a value, and nothing here logs (rule 23).
"""

import secrets
from collections.abc import Callable
from typing import Final

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.identity_and_secrets.landlord_role_password import RolePassword, RolePasswordAnswer
from sds.identity_and_secrets.rotation_call import Outcome, StepAnswer, Why, done, not_done
from sds.identity_and_secrets.rotation_values import KEPT_NOWHERE, NEW_VALUE_BYTES, RotatedValues
from sds.identity_and_secrets.scram import verifier_for
from sds.identity_and_secrets.store import SecretStore, SecretWriter, TemporarySecrets
from sds.identity_and_secrets.values import Fingerprint, SecretValue
from sds.members_and_directives.people import Client

# Whether a value signs in to the record: passed, refused as failed, or couldn't check.
type SignsIn = Callable[[SecretValue], Answer]
# Asks the landlord to give the role the password a verifier is of.
type ChangesTheRole = Callable[[SecretValue], RolePasswordAnswer]
# The values set aside for the record's password, or None when the store couldn't check.
type SetAside = Callable[[], tuple[SecretValue, ...] | None]

NOT_CHANGED: Final = {
    RolePassword.REFUSED: not_done(Outcome.FAILED, Why.PLACE_REFUSED),
    RolePassword.COULDNT_CHECK: not_done(Outcome.COULDNT_CHECK, Why.PLACE_COULDNT_CHECK),
}
NOT_SIGNED_IN: Final = {
    Answer.FAILED: not_done(Outcome.FAILED, Why.NEW_REFUSED),
    Answer.COULDNT_CHECK: not_done(Outcome.COULDNT_CHECK, Why.PATHS_COULDNT_CHECK),
}


def new_password() -> SecretValue:
    """Letters and digits alone, as the server's kit takes a role's password."""
    return SecretValue(secrets.token_hex(NEW_VALUE_BYTES))


class RecordRotation(RotatedValues):
    def __init__(
        self,
        *,
        client: Client,
        store: SecretStore,
        writer: SecretWriter,
        temporaries: TemporarySecrets,
        change: ChangesTheRole,
        signs_in: SignsIn,
        set_aside: SetAside,
        new_value: Callable[[], SecretValue] = new_password,
    ) -> None:
        super().__init__(client, store, writer, temporaries, new_value)
        self._change, self._signs_in, self._set_aside = change, signs_in, set_aside

    def check(self, work: str, secret: str, temporary: str) -> StepAnswer:
        check_the_records(secret)
        both = self._both(work, secret, temporary)
        if isinstance(both, StepAnswer):
            return both
        live = self._live(both[0])
        if isinstance(live, StepAnswer):
            return live
        unchanged = self._written_back(secret, live)
        if unchanged is not None:
            return unchanged
        changed = self._change(verifier_for(live)).answer
        if changed is not RolePassword.CHANGED:
            return NOT_CHANGED[changed]
        signed_in = self._signs_in(live)
        return done() if signed_in is Answer.PASSED else NOT_SIGNED_IN[signed_in]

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
        check_the_records(secret)
        main = self._main(secret)
        if isinstance(main, StepAnswer):
            return main
        if main.fingerprint not in (made, old):
            return KEPT_NOWHERE
        held = self._temporary(work, secret, temporary)
        gone = isinstance(held, StepAnswer)
        if gone and held.outcome is not Outcome.FAILED:
            return held
        here = {each.fingerprint: each for each in (main, held) if isinstance(each, SecretValue)}
        old_value = here.get(old) or self._kept_aside(work, secret, kept, old)
        if isinstance(old_value, StepAnswer):
            return old_value
        new_value = here.get(made)
        if new_value is None:
            why = Why.NO_TEMPORARY_VALUE
            return self._put_back(secret, old_value, why) if gone else KEPT_NOWHERE
        not_live = self._made_live(secret, old_value, new_value)
        if not_live is not None:
            return not_live
        # A temporary that's gone can't take the old value, which its copy still holds.
        if main == new_value and (gone or held == old_value):
            return done()
        return self._swapped(work, secret, temporary, old_value, new_value)

    def confirm(self, secret: str) -> StepAnswer:
        check_the_records(secret)
        main = self._main(secret)
        if isinstance(main, StepAnswer):
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        signed_in = self._signs_in(main)
        if signed_in is Answer.PASSED:
            return done()
        if signed_in is Answer.FAILED and isinstance(self._live(main), SecretValue):
            return not_done(Outcome.FAILED, Why.NOT_HEALTHY)
        return not_done(Outcome.COULDNT_CHECK, Why.HEALTH_COULDNT_CHECK)

    def delete(self, work: str, secret: str, temporary: str) -> StepAnswer:
        unsafe = self._cant_delete(secret)
        return self._deleted(work, secret, temporary) if unsafe is None else unsafe

    def delete_kept(self, work: str, secret: str, kept: str) -> StepAnswer:
        unsafe = self._cant_delete(secret)
        return self._copy_deleted(work, secret, kept) if unsafe is None else unsafe

    def _cant_delete(self, secret: str) -> StepAnswer | None:
        """Why nothing set aside may be deleted now: the secret's own value isn't shown to sign
        in."""
        if self.confirm(secret).outcome is Outcome.DONE:
            return None
        return not_done(Outcome.COULDNT_CHECK, Why.HEALTH_COULDNT_CHECK)

    def _live(self, main: SecretValue) -> SecretValue | StepAnswer:
        """The value the role has now: the secret's, or one set aside. Couldn't check when none
        signs in: the record may take nobody just now."""
        signed_in = self._signs_in(main)
        if signed_in is Answer.PASSED:
            return main
        if signed_in is Answer.COULDNT_CHECK:
            return NOT_SIGNED_IN[signed_in]
        aside = self._set_aside()
        if aside is None:
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        found = next((each for each in aside if self._signs_in(each) is Answer.PASSED), None)
        return NOT_SIGNED_IN[Answer.COULDNT_CHECK] if found is None else found

    def _made_live(self, secret: str, old: SecretValue, new: SecretValue) -> StepAnswer | None:
        """The role has the new value and no longer the old (rule 16), or why not: failed once the
        old value is back."""
        if self._signs_in(new) is not Answer.PASSED:
            changed = self._change(verifier_for(new)).answer
            if changed is RolePassword.COULDNT_CHECK:
                return NOT_CHANGED[changed]
            if changed is not RolePassword.CHANGED:
                return self._put_back(secret, old, Why.PLACE_REFUSED)
        for value, other, expected, why in (
            (new, old, Answer.PASSED, Why.NEW_REFUSED),
            (old, new, Answer.FAILED, Why.OLD_OPENS),
        ):
            signed_in = self._signs_in(value)
            # A record that takes nobody just then would look like one that refuses this value.
            if signed_in is Answer.FAILED and self._signs_in(other) is not Answer.PASSED:
                signed_in = Answer.COULDNT_CHECK
            if signed_in is Answer.COULDNT_CHECK:
                return NOT_SIGNED_IN[signed_in]
            if signed_in is not expected:
                return self._put_back(secret, old, why)
        return None

    def _put_back(self, secret: str, old: SecretValue, why: Why) -> StepAnswer:
        """The role has the old value again, and the secret holds it: failed, naming `why`. Until
        both are shown, the old value isn't known to be back. A landlord that refused the change
        changed nothing, and isn't asked for another."""
        back = (
            (
                why is Why.PLACE_REFUSED
                or self._change(verifier_for(old)).answer is RolePassword.CHANGED
            )
            and self._signs_in(old) is Answer.PASSED
            and self._holds(secret, old)
        )
        return not_done(Outcome.FAILED if back else Outcome.NOT_PUT_BACK, why)


def check_the_records(secret: str) -> None:
    if secret != RECORD_PASSWORD:
        raise ValueError("this rotates the record's password, and no other secret")
