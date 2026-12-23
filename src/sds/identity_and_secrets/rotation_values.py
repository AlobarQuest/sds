"""What every rotation of a secret SDS makes for itself does with its values, whatever uses the
secret (house rules 1 and 2; rules 21, 23, 25): the new value made in the work's temporary secret,
the old one kept aside in a copy, the swap of the two, and the deletes. What uses the secret is its
own rotation's: Change Manager's credential's (`rotation`), and the record's password's
(`record_rotation`).

The secret names check follows a name held by `check_rotated` or `check_kept`, as the first
statement of the function that asks the store with it.
"""

import secrets
from collections.abc import Callable
from typing import Final

from sds.identity_and_secrets.inventory import KEPT, ROTATED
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

# The new value's randomness, in bytes, before it's written as text.
NEW_VALUE_BYTES: Final = 32

# The answer that comes to the Warden when the store no longer holds a value the step needs.
KEPT_NOWHERE: Final = not_done(Outcome.NOT_PUT_BACK, Why.A_VALUE_KEPT_NOWHERE)


def new_text() -> SecretValue:
    return SecretValue(secrets.token_urlsafe(NEW_VALUE_BYTES))


class RotatedValues:
    """The values of the secrets SDS rotates for `client`, in its `store`. `new_value` generates a
    new one."""

    def __init__(
        self,
        client: Client,
        store: SecretStore,
        writer: SecretWriter,
        temporaries: TemporarySecrets,
        new_value: Callable[[], SecretValue],
    ) -> None:
        self.client = client
        self._store, self._writer, self._temporaries = store, writer, temporaries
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

    def _both(
        self, work: str, secret: str, temporary: str
    ) -> tuple[SecretValue, SecretValue] | StepAnswer:
        """The old value and the new, before anything live changes, or why the check can't go on:
        a value that isn't there only fails the round then."""
        old = self._main(secret)
        if isinstance(old, StepAnswer):
            gone = old.outcome is Outcome.NOT_PUT_BACK
            return not_done(Outcome.FAILED, Why.NO_MAIN_VALUE) if gone else old
        new = self._temporary(work, secret, temporary)
        if isinstance(new, StepAnswer):
            return new
        return not_done(Outcome.FAILED, Why.THE_SAME_VALUE) if old == new else (old, new)

    def _written_back(self, secret: str, value: SecretValue) -> StepAnswer | None:
        """`value` written into the secret, which shows SDS can change it: why it can't, or None."""
        check_rotated(secret)
        written = write(self._writer, self.client, secret, value)
        if written.answer is Write.REFUSED:
            return not_done(Outcome.FAILED, Why.CANT_CHANGE)
        if written.answer is not Write.WRITTEN:
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        return None

    def keep(self, work: str, secret: str, temporary: str, made: Fingerprint) -> StepAnswer:
        """`made` is the new value's fingerprint, from Make's reply. No switch was asked for since
        the new value was made, so the secret's value is the old one."""
        check_rotated(secret)
        main = self._main(secret)
        if isinstance(main, StepAnswer):
            return main
        old = main
        if main.fingerprint == made:
            held = self._temporary(work, secret, temporary)
            if isinstance(held, StepAnswer):
                return KEPT_NOWHERE if held.outcome is Outcome.FAILED else held
            old = held
        if old.fingerprint == made:
            return KEPT_NOWHERE
        answer = self._copy(work, kept_of(secret), old)
        if answer.answer is Create.CREATED:
            return done(new=made, kept=answer.secret_id, old=old.fingerprint)
        if answer.answer is Create.REFUSED:
            return not_done(Outcome.REFUSED, Why.STORE_REFUSED)
        return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)

    def _kept_aside(
        self, work: str, secret: str, kept: str, old: Fingerprint
    ) -> SecretValue | StepAnswer:
        """The old value, from its copy, or the answer when the copy doesn't give it."""
        copy = self._copied(work, kept_of(secret), kept)
        if copy.answer is TemporaryRead.COULDNT_CHECK:
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        if copy.value is None or copy.value.fingerprint != old:
            return KEPT_NOWHERE
        return copy.value

    def _copy(self, work: str, kept: str, value: SecretValue) -> CreateAnswer:
        check_kept(kept)
        return create_temporary(self._temporaries, self.client, work, kept, value)

    def _copied(self, work: str, kept: str, copy: str) -> TemporaryReadAnswer:
        check_kept(kept)
        return read_temporary(self._temporaries, self.client, work, kept, copy)

    def _delete_copy(self, work: str, kept: str, copy: str) -> DeleteAnswer:
        check_kept(kept)
        return delete_temporary(self._temporaries, self.client, work, kept, copy)

    def _main(self, secret: str) -> SecretValue | StepAnswer:
        """The secret's value, or the answer when the store doesn't give it. One that isn't there
        is never failed, which would say that the old value is back."""
        check_rotated(secret)
        main = read(self._store, self.client, secret)
        if main.answer is Read.NOT_THERE:
            return not_done(Outcome.NOT_PUT_BACK, Why.NO_MAIN_VALUE)
        if main.answer is not Read.THE_VALUE:
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        assert main.value is not None
        return main.value

    def _temporary(self, work: str, secret: str, temporary: str) -> SecretValue | StepAnswer:
        """The temporary secret's value, or the answer when the store doesn't give it: failed when
        it's gone."""
        check_rotated(secret)
        held = read_temporary(self._temporaries, self.client, work, secret, temporary)
        if held.answer is TemporaryRead.REFUSED:
            return not_done(Outcome.FAILED, Why.NO_TEMPORARY_VALUE)
        if held.answer is not TemporaryRead.THE_VALUE:
            return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
        assert held.value is not None
        return held.value

    def _deleted(self, work: str, secret: str, temporary: str) -> StepAnswer:
        check_rotated(secret)
        deleted = delete_temporary(self._temporaries, self.client, work, secret, temporary)
        return _said_of(deleted)

    def _copy_deleted(self, work: str, secret: str, kept: str) -> StepAnswer:
        return _said_of(self._delete_copy(work, kept_of(secret), kept))

    def _swapped(
        self, work: str, secret: str, temporary: str, old: SecretValue, new: SecretValue
    ) -> StepAnswer:
        """The secret takes the new value, then the temporary the old. The new value is live and
        checked by now, so a write that doesn't land leaves it live and asks again: a store that
        refuses is couldn't check too, since making the old value live again would undo a switch
        that passed its checks."""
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


def _said_of(deleted: DeleteAnswer) -> StepAnswer:
    if deleted.answer in (Delete.DELETED, Delete.NOT_THERE):
        return done()
    if deleted.answer is Delete.REFUSED:
        return not_done(Outcome.REFUSED, Why.STORE_REFUSED)
    return not_done(Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)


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
