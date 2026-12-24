"""Opening the record while its role's password is being changed (rule 21).

A rotation gives the role a new password before the store's secret holds it, so for a moment, and
for longer when the instance stops there, the secret's value is refused and the one set aside in
the store is the role's. `connected` tries the secret's value, and only when that one is refused
the others. Which one opened is in no log line, and neither is a value (rule 23).
"""

from collections.abc import Callable, Iterable

import psycopg
import structlog

from sds.checks.result import Answer
from sds.identity_and_secrets.values import SecretValue

LOG = structlog.get_logger(__name__)


def password_was_refused(error: BaseException) -> bool:
    """Whether a connection ended once the server had asked for its password and was given it. A
    server that can't be reached, or that asked for none, didn't refuse one."""
    if not isinstance(error, psycopg.OperationalError):
        return False
    return error.pgconn is not None and bool(error.pgconn.used_password)


def connected[C](
    connect: Callable[[SecretValue], C],
    password: SecretValue,
    set_aside: Callable[[], Iterable[SecretValue]],
) -> C:
    """The connection `connect` opens with `password`, or with the first of the values
    `set_aside` gives that opens one when it's refused. What it raised first, when none does."""
    try:
        return connect(password)
    except psycopg.OperationalError as error:
        if not password_was_refused(error):
            raise
        # Not swallowed: raised again below unless a value set aside opens the record.
        refused = error
    for value in set_aside():
        try:
            opened = connect(value)
        except psycopg.OperationalError as error:
            if not password_was_refused(error):
                raise
            continue
        LOG.warning("the record opened with a password set aside by a rotation, not the secret's")
        return opened
    raise refused


def signs_in(connect: Callable[[SecretValue], psycopg.Connection], value: SecretValue) -> Answer:
    """Whether the record's role signs in with `value`: failed when the server refused it."""
    try:
        connect(value).close()
    except Exception as error:
        if password_was_refused(error):
            return Answer.FAILED
        # Not swallowed: couldn't check is the third answer. Its type alone is logged, since its
        # text can hold a part of the address.
        LOG.warning("the record couldn't be asked to sign in", error=type(error).__name__)
        return Answer.COULDNT_CHECK
    return Answer.PASSED
