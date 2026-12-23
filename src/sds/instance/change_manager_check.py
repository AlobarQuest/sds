"""The instance's ask of Change Manager's credential check, for a rotation (rule 16) and for
the lane that puts a credential back (`sds.instance.credential_lane`).

Once a rotation has placed the new value, and at each run of the lane, the instance asks Change
Manager, at the host its setting names, whether the instance takes the credential Change Manager
holds now (`sds.change_manager.credential_check`). It's one GET of that path alone, through the
outbound guard, with no credential, under the instance's read time limit. It asks for a check begun
after the ask (`FRESH`), so an answer Change Manager kept from before a place is never this one.
Change Manager makes its own call to the instance's paths to answer, so a value placed but not taken
is failed, never passed.

The reply is checked before it's used (rule 30): only a 200 that's exactly the one field, holding
passed or failed, gives that answer. Couldn't check, any other reply, a redirect, the guard's
refusal, or no reply is couldn't check (build quality 2).
"""

from typing import Final

import structlog

from sds.change_manager.credential_check import ANSWER_FIELD, FRESH
from sds.change_manager.sign_in_parts import CREDENTIAL_CHECK_PATH
from sds.checks.json_object import object_from
from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import (
    NoAnswer,
    Outbound,
    Refused,
    address,
    get_permit_for,
    seconds,
)

HEADERS: Final = {"User-Agent": "sds-change-manager-check/1", **FRESH}
# The answers the reply may give, by how `Answer` spells them; couldn't check is any other.
GIVEN: Final = {answer.value: answer for answer in (Answer.PASSED, Answer.FAILED)}

LOG = structlog.get_logger(__name__)


def credential_taken(host: str, outbound: Outbound, *, timeout: float) -> Answer:
    """Change Manager's answer, at `host`, to whether the instance takes the credential it holds."""
    host, path = address(host, CREDENTIAL_CHECK_PATH)
    try:
        reply = outbound.send(
            "GET",
            host,
            path,
            query=(),
            headers=HEADERS,
            permit=get_permit_for(host, path),
            credential=None,
            body=None,
            timeout=seconds(timeout),
        )
    except (Refused, NoAnswer) as error:
        # Not swallowed: the guard refused, or no usable reply came, which is couldn't check,
        # logged by the error's type alone.
        LOG.warning("change manager check couldn't ask", error=type(error).__name__)
        return Answer.COULDNT_CHECK
    given = object_from(reply.body) if reply.status == 200 else None
    if given is None or given.keys() != {ANSWER_FIELD}:
        LOG.warning("change manager check not in its form", status=reply.status)
        return Answer.COULDNT_CHECK
    value = given[ANSWER_FIELD]
    return GIVEN.get(value, Answer.COULDNT_CHECK) if type(value) is str else Answer.COULDNT_CHECK
