"""Changing one database role's password: a client's ask for the role its instance runs as in its
own record. The body is checked against its contract before use (rule 30), the instance's caller's
contract being the authority (`landlord_role_password`).

- The database and the role are the landlord's own list's (`clients`, a record's `role`), never the
  ask's (rule 18). Another client's record, a member's database, or a name on no list is the one
  refusal, and nothing is run. A record listed with no role is couldn't check: the list has to be
  written again, by the server's kit.
- The ask gives the new password's verifier alone, checked to be exactly one, so it can hold nothing
  that ends the statement it's in. The statement goes to `psql` in the database's container on its
  standard input, with the database told to log no statement (rule 23). No command line, log line,
  reason, or reply holds it.
- Asked again with the same password, the role has it again (rule 21). One record's asks take turns.

A body not of its contract is `400`. A list or Docker that fails is `503`, with its reason logged;
the password may then have changed, so the caller asks again.
"""

import io
from typing import Final

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_replies import RESOURCE, is_a_name
from sds.identity_and_secrets.landlord_role_password import (
    CHANGED_STATUS,
    ROLE_PASSWORD_KEYS,
    VERIFIER_KEY,
)
from sds.identity_and_secrets.outbound import FileBody
from sds.identity_and_secrets.scram import is_a_verifier
from sds.landlord.answers import MALFORMED, Answer, couldnt_check, refused
from sds.landlord.asks import Landlord
from sds.landlord.clients import NOBODYS, ListError
from sds.landlord.journal import JournalError
from sds.landlord.launches import Launches
from sds.landlord.postgres_commands import failed_reason, role_password_command
from sds.landlord.vendors import VendorFailed

SECONDS: Final = 30
NO_ROLE: Final = "the list gives the client's record no role"
STATEMENTS: Final = """
SET log_statement = 'none';
SET log_min_error_statement = 'panic';
SET log_min_duration_statement = -1;
ALTER ROLE :"role" PASSWORD '{verifier}';
"""


def answer_role_password_ask(landlord: Landlord, path: str, client: str, body: bytes) -> Answer:
    """The answer to `client`'s ask to change its record's role's password, with `body`."""
    given = object_from(body) or {}
    resource, verifier = given.get(RESOURCE), given.get(VERIFIER_KEY)
    if set(given) != ROLE_PASSWORD_KEYS or not is_a_name(resource):
        return Answer(MALFORMED)
    if not isinstance(verifier, str) or not is_a_verifier(verifier):
        return Answer(MALFORMED, resource=resource)
    try:
        record = landlord.clients.read().get(client, NOBODYS).record
        if record is None or record.name != resource:
            return refused(resource)
        if record.role is None:
            return couldnt_check(resource, NO_ROLE)
        _change(landlord.launches, record.uuid, record.role, verifier)
    except (ListError, JournalError, VendorFailed) as error:
        # Not swallowed: couldn't check is answered 503, and its reason, which holds no secret,
        # goes to the log line.
        return couldnt_check(resource, str(error))
    return Answer(CHANGED_STATUS, {RESOURCE: resource}, resource)


def _change(launches: Launches, container: str, role: str, verifier: str) -> None:
    statements = STATEMENTS.format(verifier=verifier).encode()
    given = FileBody(io.BytesIO(statements), len(statements))
    command = role_password_command(role, SECONDS)
    with launches.lock(f"role password {container}"):
        ran = launches.docker.execute_from(container, command, given, SECONDS)
    if ran.exit_code != 0:
        raise VendorFailed(failed_reason("psql", ran.exit_code, ran.output))
