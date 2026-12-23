"""The running commit, read again, for an app Release deployed (D-149).

Release deployed the app when `sds.release.deployed.deployed_in_round` says so for this round; only
then is there a read here (`reads_again`), and only for work that hasn't ended: the Warden's close,
or the client's cancel, is the stage's account, so it reads nothing again (D-152). The read waits
the set time (`wait`), which the conveyor keeps: it doesn't place the read's call before the wait is
over (`is_a_read`). The merged commit is the one Release's done line names, the commit Release's
write put on the default branch in this round, read from the record (`sds.release.merged`): the
candidate's commit, or the merge commit of its pull request. The read is asked at the address the
footprint's Release part keeps, which the conveyor passes in; with none passed in, or one for an app
that doesn't deploy, it raises an error by name (`deploys`). Each try of a read, and each new read,
also waits its pause before it's read (`read_pause`). Once the read passes, the stage asks
the health read (`health_after`), which has no wait of its own.

The merged commit gives its part of the done line. Another commit gives a new read under the next
read's name, with tries of its own, so the work stays at Watch and report. Past the stage's time
limit, the reads slow down, and one that gives the same answer again isn't recorded
(`slower_reads`). The reply is read only when the module itself gave it, and strictly: one about
another host or path is couldn't check, raised by name (rule 30). A read acts on nothing, and
nothing given back holds the app's address outside the read's own ask (rule 23)."""

from typing import Final

from sds.make.candidate import Candidate
from sds.members_and_directives.footprint import Deploys
from sds.modules.running_commit import call as running_commit
from sds.modules.running_commit.answers import Report
from sds.orchestrator.calls import Call, ModuleCall
from sds.orchestrator.entries import Made
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import TRIES, numbered
from sds.release.deployed import deployed_in_round
from sds.release.merged import merge_commit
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
    """None for work with no read here. Otherwise the call to give back until the app reports the
    merged commit, and then the done line's part that says so."""
    if not reads_again(given):
        return None
    commit = merged_commit_of(given)
    part = deploys(given)
    number = 1
    while True:
        read = asked(given, _read(part, number), lambda data: reported(given, data, part, WHAT))
        if isinstance(read, Returned):
            return read
        if read == commit:
            return f"the app still reports the merged commit {commit}"
        number += 1


def reads_again(given: Given) -> bool:
    """Whether there's a read here: for work Release deployed in this round, that hasn't ended."""
    return not given.ended and deployed_in_round(given.entries, given.work, given.round)


def deploys(given: Given) -> Deploys:
    """The footprint Release part the conveyor passed in, for an app that deploys; with none, or
    one for an app that doesn't deploy, an error by name."""
    part = given.release_part
    if not isinstance(part, Deploys):
        raise NoReleasePartError(given.work)
    return part


def is_a_read(call: Call) -> bool:
    """Whether the call is one of this stage's reads of the running commit, of the merged commit
    or of the rollback (`app_back`): its only calls to the running-commit module."""
    return isinstance(call, ModuleCall) and call.module == running_commit.MODULE


def merged_commit_of(given: Given) -> str:
    """The commit Release's write put on the default branch in this round: the merge commit of its
    pull request (`sds.release.merged`), or otherwise the candidate's commit. With no candidate that
    holds a commit, an error by name."""
    commit = merged_candidate(given).commit
    assert commit is not None
    return merge_commit(given.entries, given.work, given.round) or commit


def merged_candidate(given: Given) -> Candidate:
    """This round's candidate, from this work's own `Made`: its commit is the merged commit, and
    its base the commit before the merge. With no candidate that holds a commit, an error by
    name."""
    made = next(
        (
            entry.candidate
            for entry in given.entries
            if isinstance(entry, Made)
            and (entry.work, entry.round) == (given.work, given.round)
            and entry.candidate.commit is not None
        ),
        None,
    )
    if made is None:
        raise NothingMergedError(given.work)
    return made


def _read(part: Deploys, number: int) -> Ask:
    return running_commit_read(
        part,
        numbered(READ, number),
        WHAT,
        "the running-commit module is asked again for the commit the member's app runs",
    )


def running_commit_read(
    part: Deploys, name: str, what: str, line: str, *, stuck_line: str | None = None
) -> Ask:
    """A read of the commit the app runs, at the address the footprint's Release part keeps: it
    acts on nothing and deletes nothing. With a `stuck_line`, the work is stuck on it when no try
    could check."""
    return Ask(
        name=name,
        what=what,
        module=running_commit.MODULE,
        ask=running_commit.ask(part.running_commit_host, part.running_commit_path),
        may_act_on=(),
        may_delete=(),
        line=line,
        tries_used=TRIES_USED,
        stuck_line=stuck_line,
    )


def reported(given: Given, data: object, part: Deploys, what: str) -> ReadReply[str | None]:
    """The commit a running-commit read's reply reports, read strictly against the footprint's
    address; None for the module's own couldn't check. A reply that can't be read raises."""
    answer = running_commit.read_reply(data, part.running_commit_host, part.running_commit_path)
    couldnt_check = answer.answer is Report.COULDNT_CHECK
    if couldnt_check and answer.reason != running_commit.COULDNT_READ:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, what)
    return ReadReply(answer.commit, couldnt_check)
