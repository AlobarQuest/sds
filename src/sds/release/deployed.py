"""Whether Release deployed this round's merged commit: the one home of that fact (build quality 1).

Release deployed it when, in the round, a call of Release's to the running-commit module comes
before Release's done line. Release makes that call only after the deploy started, and gives its
done line for an app that deploys only once that read reported the candidate's commit
(`sds.release.deploy`). A read recorded after the done line isn't Release's path, so it isn't a
deploy. It's read from the record alone, in the record's order.

`deployed_before` says whether Release ever deployed one of a member's apps, from every work the
record holds.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_replies import RESOURCE
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Entry, Outcome, StageLine
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from sds.record.work_list import Gist, UnreadWork, WorkList, member_of


def deployed_in_round(entries: Sequence[Entry], work: str, round: int) -> bool:
    """Whether Release deployed `work`'s merged commit in `round`."""
    here = [
        entry
        for entry in entries
        if (entry.work, entry.stage, entry.round) == (work, Stage.RELEASE, round)
    ]
    done = next(
        (
            n
            for n, entry in enumerate(here)
            if isinstance(entry, StageLine) and entry.outcome is Outcome.DONE
        ),
        None,
    )
    if done is None:
        return False
    return any(_a_read(entry) for entry in here[:done])


@dataclass(frozen=True)
class _Deployed:
    """A work's member, and each app Release deployed in it, by the landlord's name."""

    member: MemberName | None
    apps: frozenset[str]


def _deployed(work: str, entries: Sequence[Entry]) -> _Deployed:
    asked = {(entry.round, app) for entry in entries if (app := _app_asked(entry)) is not None}
    return _Deployed(
        member_of(work, entries),
        frozenset(app for round, app in asked if deployed_in_round(entries, work, round)),
    )


DEPLOYED: Final = Gist("the apps a work deployed", _deployed)


def deployed_before(works: WorkList, member: MemberName, app: str) -> bool:
    """Whether Release deployed the member's `app`, by the landlord's name, in any round of any
    work. A work that can't be read and may be the member's may have, so it counts as one that did.
    Raises when the works can't be listed or read."""
    return any(
        its.may_be_of(member)
        if isinstance(its, UnreadWork)
        else its.member == member and app in its.apps
        for its in works.gists(DEPLOYED).values()
    )


def _app_asked(entry: Entry) -> str | None:
    """The app that Release's call to the secret store module names, or None for any other entry."""
    if not (isinstance(entry, Called) and isinstance(entry.call, ModuleCall)):
        return None
    if (entry.stage, entry.call.module) != (Stage.RELEASE, SECRET_STORE):
        return None
    body = object_from(entry.call.ask)
    app = None if body is None else body.get(RESOURCE)
    return app if isinstance(app, str) else None


def _a_read(entry: Entry) -> bool:
    return (
        isinstance(entry, Called)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == running_commit.MODULE
    )
