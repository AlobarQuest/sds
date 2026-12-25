"""What a cancel or a close says was done at the stage where the work stood (HQ decision D-151).

When work that reached Make is cancelled or closed, its `Cancelled` or `Closed` entry is the account
of the stage where it stood (rule 6), and that stage gets no second line. The account is built when
the act is taken, from the record alone and by no model: one of the fixed texts here, filled with
values the record holds that are checked where they're kept. Those are a candidate's commit and
base, the outcome of Verify's line, the commit the app reported to Watch and report's read, the
revert commit the rollback's reply names, and the names of the branches SDS wrote: never an address,
a reply's own words, or anything a client typed (rule 23). A cancel at a stage says what a close
there says.

- Make: the candidate the round's `Made` holds, or that nothing was made yet; and for work stuck
  there, then what the stuck line said, read again from the reply the stuck entry names
  (`sds.make.stuck.stuck_line`).
- Verify: the candidate Verify had, and whether Verify's check had given its line, by its outcome.
- Release: whether Release's write merged the candidate, read as `sds.release.not_deployed` reads
  it, and the settings Release had set and hadn't deployed, by name and never by value, read as
  `sds.release.settings_not_deployed` reads them (D-160). A read that couldn't check says so, never
  that it wasn't merged or set (build quality 2). Release's line, when it's in the record before
  the work moves on, is named by its outcome in its place.
- Watch and report: for work whose rollback was asked, stuck, held, or neither, how far it got
  (`sds.watch_and_report.revert.stands`): the rollback wasn't deployed and the revert wasn't
  written, with what SDS knows the app runs (D-162); the deploy started and the app hasn't reported
  the commit before the merge; or, once held, that the app runs that commit, and whether the revert
  wasn't written, was written and the default branch wasn't moved to it, or is on the default branch
  (D-158). Then each branch is named, deleted or left (`branches_left`). A stuck call that isn't the
  rollback's raises by name. For work waiting on this round's
  failed health read with no rollback asked (D-157 A), read from the record by
  `sds.watch_and_report.health_after.health_failed`: that the app failed its health check after the
  release, that it was already failing before the merge, or that SDS couldn't say whether it was,
  that no revert was written, and that the release stays live; then each round branch, deleted or
  left. For work held with nothing rolled back (D-154 addition 3, D-156 change 4): that the app
  failed its health check after the release, that the release changed a setting, which a revert
  doesn't undo, so nothing was rolled back, and that the app is still running the failed release;
  then each round branch. For other work, what its latest
  read of the running commit had found, read strictly, and only when the module itself replied
  (rule 30); or that it had no reply yet; or that Release deployed no app to read. Watch and
  report's own line, naming each round branch, stays its own (D-152).

The Warden's second close of ended work, at Make or later, is Watch and report's account (D-153): it
names each branch SDS left (`sds.watch_and_report.branches.branches_left`), by the name SDS gave it,
and each it may have left (`branches_maybe_left`), since the record doesn't say what a write of it
did, as when work ended at Make before the write's reply. Only with neither does it say that none
was left.

Work ended before Make keeps no account: nothing was made, and its close or cancel says enough.
"""

from collections.abc import Sequence
from typing import Final

from sds.make.candidate import Candidate
from sds.make.stuck import stuck_line
from sds.modules.running_commit import call as running_commit
from sds.modules.running_commit.answers import Report
from sds.orchestrator.entries import FROM_MAKE, Called, Entry, Replied
from sds.orchestrator.place import Place, round_candidate
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import by_the_module
from sds.release.deployed import deployed_in_round
from sds.release.not_deployed import merged_but_not_deployed_at
from sds.release.settings_not_deployed import settings_set_but_not_deployed_at
from sds.watch_and_report.app_back import RUNS_UNKNOWN, STILL_RUNNING
from sds.watch_and_report.branches import all_branches, branches_left, branches_maybe_left
from sds.watch_and_report.health_after import FailedHealth, health_failed
from sds.watch_and_report.read_again import is_a_read, merged_commit_of
from sds.watch_and_report.revert import Stands, check_its_place, rollback_asked, stands

CANDIDATE: Final = "the candidate {commit}, on the base {base}"
NO_COMMIT: Final = "a candidate with no commit"
NO_CANDIDATE: Final = "no candidate"

MADE: Final = "Make had made {candidate}"
NOTHING_MADE: Final = "Make had made nothing yet"

VERIFY_HAD: Final = "Verify had {candidate}"
LINE_GIVEN: Final = "Verify's check had given its line: {outcome}"
NO_LINE: Final = "Verify's check hadn't given its line"

RELEASE_LINE: Final = "Release had given its line: {outcome}"
MERGED: Final = "Release had merged {candidate}, and hadn't deployed it"
NOT_MERGED: Final = "Release hadn't merged {candidate}"
MERGE_COULDNT_CHECK: Final = "Release couldn't check whether it had merged {candidate}"
SET_NOT_DEPLOYED: Final = "Release had set {names} and hadn't deployed"
SET_COULDNT_CHECK: Final = "Release couldn't check which settings it had set"

NOTHING_TO_READ: Final = "Release deployed no app, so Watch and report had nothing to read"
NO_READ_YET: Final = "Watch and report had no reply yet to its read of the running commit"
READ: Final = "Watch and report read that the app runs the commit {commit}"
READ_COULDNT_CHECK: Final = "Watch and report couldn't check the running commit"

BRANCH_LEFT: Final = "Watch and report left the {what} {branch}"
BRANCH_MAYBE_LEFT: Final = "Watch and report may have left the {what} {branch}"
NO_BRANCH_LEFT: Final = "Watch and report left no round branch"
BRANCH_GONE: Final = "Watch and report deleted the {what} {branch}, or found it gone"

NOT_DEPLOYED: Final = "the rollback wasn't deployed and the revert wasn't written; {running}"
RUNS_ANOTHER: Final = "the app reported it runs the commit {commit}, not the merged one"
NOT_BACK: Final = (
    "the rollback's deploy started, and the app hadn't reported the commit before the merge; the "
    "revert wasn't written"
)
APP_BACK: Final = "the app runs the commit before the merge, {commit}; {branch}"
DEPLOY_UNKNOWN: Final = (
    "SDS couldn't check whether the rollback's deploy started, and the revert wasn't written"
)
REVERT_NOT_WRITTEN: Final = (
    "no written revert is in the record, and the default branch still holds the merge"
)
BRANCH_NOT_MOVED: Final = (
    "the revert {revert} was written, and the default branch wasn't moved to it"
)
MOVE_UNKNOWN: Final = (
    "the revert {revert} was written, and SDS couldn't check whether the default branch was moved "
    "to it"
)
OTHER_FILES: Final = (
    "the revert {revert} merged, and the default branch's files aren't the ones it holds"
)
FOLLOWED: Final = "the default branch holds the revert {revert}"

FAILED_AFTER: Final = "the app failed its health check after the release, and "
STAYS_LIVE: Final = "; no revert was written, and the release stays live"
ALREADY_FAILING: Final = f"{FAILED_AFTER}it was already failing before the merge{STAYS_LIVE}"
COULDNT_SAY: Final = (
    f"{FAILED_AFTER}SDS couldn't say whether it was failing before the merge{STAYS_LIVE}"
)
NOTHING_ROLLED_BACK: Final = (
    f"{FAILED_AFTER}the release changed a setting, which a revert doesn't undo, so nothing was "
    f"rolled back; {STILL_RUNNING}"
)


def account_of(place: Place, entries: Sequence[Entry]) -> str | None:
    """What was done at the stage where the work stands, from `entries`, its record; None before
    Make."""
    if place.stage not in FROM_MAKE:
        return None
    candidate = round_candidate(entries, place.round)
    match place.stage:
        case Stage.MAKE:
            made = NOTHING_MADE if candidate is None else MADE.format(candidate=_named(candidate))
            if place.stuck is None:
                return made
            return f"{made}; {stuck_line(_given(place, entries), place.stuck.call_name)}"
        case Stage.VERIFY:
            return f"{VERIFY_HAD.format(candidate=_named(candidate))}; {_verifys_line(place)}"
        case Stage.RELEASE:
            return _release(place, entries, _named(candidate))
        case _:
            return _watch_and_report(place, entries)


def account_of_the_second_close(place: Place, entries: Sequence[Entry]) -> str:
    """Watch and report's account for the Warden's second close, from `entries`, its record: each
    branch left, and each that may have been, or that none was (D-153)."""
    given = _given(place, entries)
    said = [
        *(BRANCH_LEFT.format(what=each.what, branch=each.branch) for each in branches_left(given)),
        *(
            BRANCH_MAYBE_LEFT.format(what=what, branch=branch)
            for what, branch in branches_maybe_left(given)
        ),
    ]
    return "; ".join(said) if said else NO_BRANCH_LEFT


def _rollback(place: Place, given: Given) -> str:
    """How far the rollback got (D-158, D-162), and each branch, deleted or left."""
    return "; ".join((_how_far(place, given, stands(given)), *_branches(given)))


def _how_far(place: Place, given: Given, rollback: Stands) -> str:
    if place.held is not None and place.held.commit is not None:
        if rollback.revert is None:
            branch = REVERT_NOT_WRITTEN
        else:
            said = {True: FOLLOWED, False: BRANCH_NOT_MOVED, None: MOVE_UNKNOWN}
            line = said[rollback.followed]
            if rollback.other_files and rollback.followed is not True:
                line = OTHER_FILES
            branch = line.format(revert=rollback.revert)
        return APP_BACK.format(commit=place.held.commit, branch=branch)
    if rollback.deployed is None:
        return DEPLOY_UNKNOWN
    if rollback.deployed:
        return NOT_BACK
    if rollback.runs is None:
        running = RUNS_UNKNOWN
    elif rollback.runs == merged_commit_of(given):
        running = STILL_RUNNING
    else:
        running = RUNS_ANOTHER.format(commit=rollback.runs)
    return NOT_DEPLOYED.format(running=running)


def _left_live(failed: FailedHealth) -> str | None:
    """What a close says of a failed health read with no rollback asked: the app was already failing
    before the merge, or SDS couldn't say whether it was, for a candidate with no statement that the
    Warden hasn't retried (D-157 A); or the work is held with nothing rolled back (D-154 addition
    3). None when the rollback is asked."""
    if failed.failing_before is True:
        return ALREADY_FAILING
    if failed.waits_for_the_retry:
        return COULDNT_SAY
    if failed.holds_as_it_is:
        return NOTHING_ROLLED_BACK
    return None


def _branches(given: Given) -> list[str]:
    """Each round branch, deleted or left, or that none was left."""
    left = branches_left(given)
    branches = [
        (BRANCH_LEFT if each in left else BRANCH_GONE).format(what=each.what, branch=each.branch)
        for each in all_branches(given)
    ]
    return branches or [NO_BRANCH_LEFT]


def _given(place: Place, entries: Sequence[Entry]) -> Given:
    return Given(work=place.work, stage=place.stage, round=place.round, entries=tuple(entries))


def _named(candidate: Candidate | None) -> str:
    if candidate is None:
        return NO_CANDIDATE
    if candidate.commit is None:
        return NO_COMMIT
    return CANDIDATE.format(commit=candidate.commit, base=candidate.base)


def _verifys_line(place: Place) -> str:
    """`place.line` is the line of the stage and round where the work stands: here, Verify's."""
    if place.line is None:
        return NO_LINE
    return LINE_GIVEN.format(outcome=place.line.outcome.value)


def _release(place: Place, entries: Sequence[Entry], candidate: str) -> str:
    """Release's line, when it's in the record before the work moves on; otherwise whether the
    write merged the candidate, and the settings set and not deployed, when there are any."""
    if place.line is not None:
        return RELEASE_LINE.format(outcome=place.line.outcome.value)
    merged = merged_but_not_deployed_at(place, entries, place.round)
    if merged is None:
        said = MERGE_COULDNT_CHECK.format(candidate=candidate)
    else:
        said = (MERGED if merged else NOT_MERGED).format(candidate=candidate)
    settings = settings_set_but_not_deployed_at(place, entries, place.round)
    if settings is None:
        return f"{said}; {SET_COULDNT_CHECK}"
    if settings:
        return f"{said}; {SET_NOT_DEPLOYED.format(names=', '.join(settings))}"
    return said


def _watch_and_report(place: Place, entries: Sequence[Entry]) -> str:
    given = _given(place, entries)
    if place.stuck is not None:
        check_its_place(given, place.stuck.call_name)
    if rollback_asked(given):
        return _rollback(place, given)
    if not deployed_in_round(entries, place.work, place.round):
        return NOTHING_TO_READ
    failed = health_failed(given)
    said = None if failed is None else _left_live(failed)
    if said is not None:
        return "; ".join((said, *_branches(given)))
    here = [entry for entry in entries if (entry.stage, entry.round) == (place.stage, place.round)]
    asks = {
        entry.call.name: entry.call.ask
        for entry in here
        if isinstance(entry, Called) and is_a_read(entry.call)
    }
    replied = next(
        (
            entry
            for entry in reversed(here)
            if isinstance(entry, Replied) and entry.call_name in asks
        ),
        None,
    )
    if replied is None:
        return NO_READ_YET
    commit = _reported(asks[replied.call_name], replied)
    return READ_COULDNT_CHECK if commit is None else READ.format(commit=commit)


def _reported(ask: str, replied: Replied) -> str | None:
    """The commit the reply reports, read strictly against the address its own call asked; None:
    couldn't check. A reply a person gave never counts (rule 16)."""
    if not by_the_module(replied):
        return None
    try:
        host, path = running_commit.asked(ask)
    except ValueError:
        # Not swallowed: an ask the record can't read is couldn't check, stated in the account.
        return None
    answer = running_commit.read_reply(replied.reply.data, host, path)
    return answer.commit if answer.answer is Report.REPORTED else None
