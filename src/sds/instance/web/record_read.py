"""The read of the record that the client's read (`GET /record`, `sds.instance.web.client_paths`)
and the Warden's read (`GET /warden/record`, `sds.instance.web.wardens_read`) share (HQ decisions
D-128 and D-129).

The token is checked with `sds.intake.keeping.who_asked` before the members or the record are read,
so a refused token, or one that couldn't be checked, reads neither (rule 30). The checker is the
path's own, and the person it names must be the kind the path expects: a person at the client on the
client's read, and the Warden on the Warden's. The instance holds one client, so both reads give the
same works: every work the record holds, as `sds.record.read_the_record` gives them, the instance's
own, which rotate its secrets, as its `the_instances_own_works` gives them, the same exposed
credentials, as its `the_exposures` gives them, and the same onboardings, as
`sds.record.onboardings` gives them, in the form `sds.instance.web.record_reply`
states. A read adds nothing to the record.

A read gives the works with 200, and its reply says that no cache may keep it. Its token refused is
400, naming the `Refusal` member. Couldn't check is 503: a checker that couldn't check, members or a
record that couldn't be read, or a work that can't go in the reply (build quality 2). Each log line
takes its event's prefix from the path, and names why the record couldn't be read, or the error's
type, never the error's text, which can repeat an entry. Each work that couldn't be read is logged
by why and the error's type, which only the log holds. A read that gives the works logs how many it
gave, and nothing they hold.
"""

from collections.abc import Callable
from types import MappingProxyType
from typing import Final

import structlog
from fastapi.responses import JSONResponse

from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.arriving import NO_TOKEN, reply
from sds.instance.web.record_reply import reply_of
from sds.intake.answers import IntakeAnswer, couldnt_check
from sds.intake.keeping import ChecksALogin, who_asked
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Portfolio
from sds.orchestrator.actors import ActorKind
from sds.record.onboardings import Onboardings, ShownOnboarding
from sds.record.read_the_record import (
    ShownExposure,
    ShownInstancesWork,
    ShownWork,
    UnreadWork,
    read_the_record,
    the_exposures,
    the_instances_own_works,
    with_the_instances,
)
from sds.record.work_list import WorkList

NOT_CACHED: Final = MappingProxyType({"Cache-Control": "no-store"})
NOT_READ: Final = couldnt_check("the record couldn't be read")

LOG = structlog.get_logger(__name__)


def members_of(prefix: str, path: str, members: Callable[[], object]) -> object:
    """The client's members, or `Unread` naming the error's type: never its text."""
    try:
        return members()
    except Exception as error:
        # Not swallowed: logged by the error's type, and unread members give couldn't check.
        error_type = type(error).__name__
        LOG.warning(f"{prefix} members unread", path=path, error_type=error_type)
        return Unread(f"the client's members couldn't be read: {error_type}")


def read_for(
    prefix: str,
    path: str,
    checker: ChecksALogin,
    expects: ActorKind,
    record: WorkList,
    members: Callable[[], object],
    onboardings: Onboardings,
    token: SecretValue | None,
) -> JSONResponse:
    """The record read for the person `checker` names, when they're the kind `expects` names."""
    if token is None:
        return reply(prefix, path, NO_TOKEN)
    who = who_asked(checker, token, expects=expects)
    if isinstance(who, IntakeAnswer):
        return reply(prefix, path, who)
    try:
        theirs = members_of(prefix, path, members)
        works = read_the_record(record, theirs)
        # A read of members that aren't a `Portfolio` is unread, and gives nothing out below.
        client = theirs.client.name if isinstance(theirs, Portfolio) else ""
        own = the_instances_own_works(record, client)
        exposures = the_exposures(record, theirs)
        shown = onboardings.shown()
    except Exception as error:
        # Not swallowed: logged by the error's type, never its text, which can repeat an entry;
        # the answer is couldn't check.
        LOG.warning(f"{prefix} record unread", path=path, error_type=type(error).__name__)
        return reply(prefix, path, NOT_READ)
    if isinstance(works, Unread):
        return _unread(prefix, path, works)
    if isinstance(own, Unread):
        return _unread(prefix, path, own)
    if isinstance(exposures, Unread):
        return _unread(prefix, path, exposures)
    return _reply_with(prefix, path, with_the_instances(works, own), shown, exposures)


def _unread(prefix: str, path: str, unread: Unread) -> JSONResponse:
    LOG.warning(f"{prefix} record unread", path=path, reason=unread.reason)
    return reply(prefix, path, NOT_READ)


def _reply_with(
    prefix: str,
    path: str,
    works: tuple[ShownWork | ShownInstancesWork | UnreadWork, ...],
    onboardings: tuple[ShownOnboarding, ...],
    exposures: tuple[ShownExposure, ...],
) -> JSONResponse:
    """The works, the onboardings, and the exposed credentials, or couldn't check when one can't go
    on the wire."""
    try:
        response = JSONResponse(reply_of(works, onboardings, exposures), headers=NOT_CACHED)
    except Exception as error:
        # Not swallowed: logged by the error's type, never its text, which can repeat an entry;
        # the answer is couldn't check.
        error_type = type(error).__name__
        LOG.warning(f"{prefix} reply unmade", path=path, error_type=error_type)
        return reply(prefix, path, NOT_READ)
    unread = [work for work in works if type(work) is UnreadWork]
    for work in unread:
        # The work's name is in the reply; its error goes only here, by its type's name.
        LOG.warning(f"{prefix} work unread", path=path, why=work.why.name, error=work.error)
    given = len(works) - len(unread)
    LOG.info(
        f"{prefix} read",
        path=path,
        works=given,
        unread=len(unread),
        onboardings=len(onboardings),
        exposures=len(exposures),
    )
    return response
