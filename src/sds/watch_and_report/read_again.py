"""The running commit, read again, for an app Release deployed (D-149).

Release deployed the app when the record holds, in this round, Release's done line and a call of
Release's to the running-commit module: Release makes that call only after the deploy started, and
gives its done line for an app that deploys only once that read reported the candidate's commit.
Only then is there a read here. The
merged commit is the one Release's done line names, this round's candidate's commit, read from the
record. The read is asked at the address the footprint's Release part keeps, which the conveyor
passes in; with none passed in, or one for an app that doesn't deploy, it raises an error by name.

The merged commit gives its part of the done line. Another commit gives a new read under the next
read's name, with tries of its own, so the work stays at Watch and report. The reply is read only
when the module itself gave it, and strictly: one about another host or path is couldn't check,
raised by name (rule 30). A read acts on nothing, and nothing given back holds the app's address
outside the read's own ask (rule 23).
"""

from typing import Final

from sds.members_and_directives.footprint import Deploys
from sds.modules.running_commit import call as running_commit
from sds.modules.running_commit.answers import Report
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Outcome, StageLine
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.calls import (
    Ask,
    CouldntCheckError,
    NoReleasePartError,
    NothingMergedError,
    ReadReply,
    asked,
)

# The call's name is what it asks.
READ: Final = "the commit the member's app reports it runs, read again"
WHAT: Final = "the running-commit read"
TRIES_USED: Final = f"the running-commit module couldn't check the read in any of its {TRIES} tries"


def read_again(given: Given) -> Returned | str | None:
    """None for work Release didn't deploy. Otherwise the call to give back until the app reports
    the merged commit, and then the done line's part that says so."""
    if not _deployed(given):
        return None
    commit = _merged(given)
    part = given.release_part
    if not isinstance(part, Deploys):
        raise NoReleasePartError(given.work)
    number = 1
    while True:
        read = asked(given, _read(part, number), lambda data: _reported(given, data, part))
        if isinstance(read, Returned):
            return read
        if read == commit:
            return f"the app still reports the merged commit {commit}"
        number += 1


def _deployed(given: Given) -> bool:
    here = [
        entry
        for entry in given.entries
        if (entry.work, entry.stage, entry.round) == (given.work, Stage.RELEASE, given.round)
    ]
    done = any(isinstance(entry, StageLine) and entry.outcome is Outcome.DONE for entry in here)
    read = any(
        isinstance(entry, Called)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == running_commit.MODULE
        for entry in here
    )
    return done and read


def _merged(given: Given) -> str:
    commit = next(
        (each.commit for each in given.round_branches() if each.round == given.round), None
    )
    if commit is None:
        raise NothingMergedError(given.work)
    return commit


def _read(part: Deploys, number: int) -> Ask:
    """Read `number`: the first keeps the read's name, and each later one counts."""
    return Ask(
        name=READ if number == 1 else f"{READ}, read {number}",
        what=WHAT,
        module=running_commit.MODULE,
        ask=running_commit.ask(part.running_commit_host, part.running_commit_path),
        may_act_on=(),
        may_delete=(),
        line="the running-commit module is asked again for the commit the member's app runs",
        tries_used=TRIES_USED,
    )


def _reported(given: Given, data: object, part: Deploys) -> ReadReply[str | None]:
    answer = running_commit.read_reply(data, part.running_commit_host, part.running_commit_path)
    couldnt_check = answer.answer is Report.COULDNT_CHECK
    if couldnt_check and answer.reason != running_commit.COULDNT_READ:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, WHAT)
    return ReadReply(answer.commit, couldnt_check)
