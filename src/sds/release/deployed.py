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

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_replies import RESOURCE
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Entry, Outcome, StageLine
from sds.orchestrator.place import first_entry
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from sds.record.work_list import UnreadWork, WorkList, read_work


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


def deployed_before(works: WorkList, member: MemberName, app: str) -> bool:
    """Whether Release deployed the member's `app`, by the landlord's name, in any round of any
    work. A work that can't be read and may be the member's may have, so it counts as one that did.
    Raises when the works can't be listed or read."""
    for work in works.works():
        entries = read_work(works, work)
        if isinstance(entries, UnreadWork):
            if entries.may_be_of(member):
                return True
            continue
        first = first_entry(work, entries)
        if first is None or MemberName(client=first.client, name=first.member) != member:
            continue
        asked = {entry.round for entry in entries if _asks_of(entry, app)}
        if any(deployed_in_round(entries, work, round) for round in asked):
            return True
    return False


def _asks_of(entry: Entry, app: str) -> bool:
    """Whether the entry is Release's call that names `app` to the secret store module."""
    if not (isinstance(entry, Called) and isinstance(entry.call, ModuleCall)):
        return False
    if (entry.stage, entry.call.module) != (Stage.RELEASE, SECRET_STORE):
        return False
    body = object_from(entry.call.ask)
    return body is not None and body.get(RESOURCE) == app


def _a_read(entry: Entry) -> bool:
    return (
        isinstance(entry, Called)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == running_commit.MODULE
    )
