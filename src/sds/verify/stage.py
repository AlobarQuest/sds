"""Verify's stage: is what was made what was approved?

It reads the approved proposal version, which is always Propose's in round 1, since a round after a
failure starts again at Make. It reads this round's candidate, and only this round's: Make's line
says done, and its `Made` is in the record. When Make's line says nothing was needed, and no
candidate was made, Verify's line says so too, and no check runs. Make's line and its candidate that
disagree, either way, raise an error by name.

A candidate with a commit is checked against the files it touches, which come from the GitHub
module's files read, a module call that acts on nothing. Until a reply to that call is in this
round's record, the stage gives back the call and runs no check. A reply from another round never
answers it, and a reply that compares another base or commit is couldn't check (rule 27). Only a
reply by the module is read: a person standing in for it is couldn't check, since SDS doesn't take
anyone's word for a step done by hand (rule 16). A candidate with no commit makes no call. Each
read is judged on its latest try's reply in this round (`this_round.tries`).

When the approved version names a dependency, and only then, the stage asks the GitHub module for
its locked version at the candidate's base and at its commit, once the files read's reply is in
this round's record, whatever that reply says. That call acts on nothing too, and its reply is read
the same way: only the module's own, only this round's, and only for the name, base, and commit
asked. The two checks of the dependency's move run on it (`dependency_move`). A name that isn't in
npm's form, or a candidate with no commit, makes no call, and both checks are couldn't check. What
triggers the call is the approved version, never the candidate (rule 34).

Then, for a candidate with a commit, two more reads, each a module call that acts on nothing, read
the same way, and asked in this order once the reads before have replies. The member's checks read
asks whether the checks the member's default branch requires passed on the candidate's exact commit
(rule 10, `member_checks`); a check not yet completed is the module's own couldn't check, so it's
asked again. The rule 34 check (`checks_untouched`) fails a candidate that changes what the
member's checks run: a workflow file under `.github/`, on the files read, or the scripts in npm's
manifest, on the scripts read, which is asked only when the manifest is among the files read and no
workflow file is.

Then the statement check and the kind check run. A statement with nothing in it and work with no
kind each add no answer, and neither is ever passed. Any check failed gives a failed line, so the
round fails (D-110). When the base check is one that failed, whatever the others answered, that line
also says, as a fact, that the proposal is out of date, and the work ends there (D-124). A base
check that passed or couldn't check says no such fact. Otherwise any check that couldn't check asks
a read again, or raises an error by name. A read is asked again when its latest reply is the
module's own couldn't check and a try is left: the files read first, then the locked version read,
the member's checks read, and the scripts read, each try with the same ask. A reply a person gave,
one that can't be read, and one about another name, base, or commit are never asked again. Otherwise
the stage raises, with no line, so the work stays at Verify until its time limit raises it (rule
21). Every read's name takes the Warden's retries' suffix (`this_round.after_retries`), so the
Warden's retry of work waiting at Verify asks each read afresh, with tries of its own, and Verify's
check runs again on the new replies. Otherwise the line says done, and names the commit it checked
(rule 27). What follows a line is the conveyor's, acceptance too.

In a round rebuilt because the default branch moved after Verify (`place.rebuilt_rounds`), for work
someone asked for, a line that would say done first asks the GitHub module whether the rebuilt
change is the same as the change of the round the client accepted (`place.accepted_round`), each
round by its candidate's base and commit (D-136, D-139). That call acts on nothing, and its reply is
read as the files read's is: only the module's own, only this round's, and only for the rounds
asked, with the module's own couldn't check asked again while a try is left. The done line then
says, as a fact, that the change is the same, different, or couldn't be compared. With no accepted
round, a candidate with no commit, or two rounds of one base and commit, there's no call, and the
change couldn't be compared. Any other reply that can't be read is couldn't be compared at once. The
answer never changes the line's outcome or its checks. Any other line says no such fact, and work
something happened to start, or whose door can't be read, makes no call.

Each line and error names checks, their answers, and how many things each examined, and nothing a
check found: no path, no statement item, no check's own words, and no reply's reason (rule 23). An
error raised because a check couldn't check also says why (`SaysWhyError.why`): each read's check
that couldn't check, with the read's reason, such as a required check that hasn't completed, and
GitHub's HTTP status where the read's reply holds one, such as "GitHub answered 403". Those
reasons are SDS's own fixed words and a number, so the runner's alert may name them.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import ClassVar, Final

from sds.checks import run_check
from sds.checks.result import Answer, Result, combine
from sds.identity_and_secrets.rotation_steps import the_rotation
from sds.make.candidate import Candidate
from sds.modules.github import (
    locked_version_call,
    member_checks_call,
    same_change_call,
    scripts_call,
)
from sds.modules.github.answers import GitHubAnswer, Read, with_status
from sds.modules.github.files_changed_call import ASKED, COULDNT_READ, MODULE, ask, read_reply
from sds.modules.github.same_change import Compared
from sds.modules.github.same_change_call import Rounds
from sds.orchestrator import this_round
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome, Proposed, Replied
from sds.orchestrator.kind_of_work import (
    REBUILT_CHANGE,
    WHY_THE_WORK_ENDS,
    Door,
    RebuiltChange,
    WhyTheWorkEnds,
)
from sds.orchestrator.place import accepted_round, proposed_here, round_candidate, where_it_stands
from sds.orchestrator.says_why import SaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import MakesLineError as MakesLineError
from sds.propose.dependency import Dependency
from sds.verify import checks_untouched, dependency_move, member_checks, touched_files
from sds.verify.kind_check import KindChecks, check_kind
from sds.verify.rotation import verify_a_rotation
from sds.verify.statement import check_statement

FILES_READ: Final = "the files the candidate changed"
MEMBER_CHECKS: Final = "the member's own checks on the candidate's commit"
SCRIPTS_READ: Final = "whether the candidate changes the scripts in npm's manifest"
NOT_BY_THE_MODULE: Final = "the reply to {} isn't by the GitHub module itself"
SAME_CHANGE: Final = "whether the rebuilt change is the same"
VERIFIED: Final = "what was made is what was approved"
COMMIT_CHECKED: Final = "the commit checked"
# Propose's round. Rounds after a failure start again at Make, so the approved version is here.
PROPOSED_IN: Final = 1


class CouldntCheckError(SaysWhyError):
    """A check, or a fact the stage needs, couldn't be read. The message says which, and `why`
    names each read's check that couldn't check with the read's reason."""

    def __init__(self, work: str, what: str, why: tuple[str, ...] = ()) -> None:
        super().__init__(f"{work}: Verify couldn't check, because {what}", why)


@dataclass(frozen=True, kw_only=True)
class VerifyStage:
    """`kind_checks` are the declared kinds of change and the check declared for each."""

    stage: ClassVar[Stage] = Stage.VERIFY
    kind_checks: KindChecks

    def run(self, given: Given) -> Returned:
        rotation = the_rotation(given)
        if rotation is not None:
            return verify_a_rotation(given, rotation)
        approved = _approved(given)
        candidate = this_round.candidate(given)
        if candidate is None:
            return Returned(
                Outcome.NOTHING_NEEDED,
                f"Make made nothing in round {given.round}, so nothing was checked",
            )
        checked = _Checked()
        for read in _reads(given, approved, candidate):
            part = read()
            if isinstance(part, Returned):
                return part
            checked.add(part)
        why = _why(checked.results)
        version = approved.version
        for answer in (
            check_statement(version, candidate),
            check_kind(version, candidate, self.kind_checks),
        ):
            if isinstance(answer, Result):
                checked.results.append(answer)
        judged = _judged(given, checked, candidate.commit, why)
        return _with_the_rebuilt_change(given, candidate, judged)


@dataclass
class _Checked:
    """Each check's result, and the reads asked again, in order, should the checks couldn't
    check."""

    results: list[Result] = field(default_factory=list)
    asked_again: list[Returned] = field(default_factory=list)

    def add(self, other: "_Checked") -> None:
        self.results.extend(other.results)
        self.asked_again.extend(other.asked_again)


def _reads(
    given: Given, approved: Proposed, candidate: Candidate
) -> list[Callable[[], Returned | _Checked]]:
    """The checks on the module's reads, in the order their calls are asked: the files read, the
    locked version read when the approved version names a dependency, the member's checks read,
    and the rule 34 check. A candidate with no commit has only the dependency's."""
    reads: list[Callable[[], Returned | _Checked]] = []
    compared = _compared(candidate)
    if compared is not None:
        reads.append(lambda: _files(given, approved, *compared))
    dependency = approved.version.dependency
    if dependency is not None:
        reads.append(lambda: _dependency_checks(given, dependency, candidate))
    if compared is not None:
        base, commit = compared
        reads.append(lambda: _member_checks(given, commit))
        reads.append(lambda: _checks_untouched(given, base, commit))
    return reads


def _tries(given: Given, name: str) -> this_round.Tries:
    """The tries in this round of the read named `name`, under the name the Warden's retries give
    it, so a retry asks it afresh."""
    return this_round.tries(given, this_round.after_retries(given, name))


def _first(tried: this_round.Tries) -> str:
    """The name of a read's first try, while no try has a reply."""
    if tried.next_name is None:
        raise ValueError("a read with no reply has its first try to ask")
    return tried.next_name


def _approved(given: Given) -> Proposed:
    stored = proposed_here(given.entries, Stage.PROPOSE, PROPOSED_IN)
    if stored is None:
        what = f"no proposal version of round {PROPOSED_IN} is stored"
        raise CouldntCheckError(given.work, what, (what,))
    return stored


def _compared(candidate: Candidate) -> tuple[str, str] | None:
    """The base and commit the files read compares, when the candidate has a commit."""
    if candidate.base is None or candidate.commit is None:
        return None
    return candidate.base, candidate.commit


def _files(given: Given, approved: Proposed, base: str, commit: str) -> Returned | _Checked:
    """The files check on the latest try's reply, with the next try should it couldn't check; or
    the files read's first try until a try has a reply."""
    tried = _tries(given, FILES_READ)
    if tried.replied is None:
        return _files_call(_first(tried), base, commit)
    read = read_reply(tried.replied.reply.data, base, commit)
    its_own = read.answer is Read.COULDNT_CHECK and read.reason == COULDNT_READ
    again = tried.asked_again(its_own)
    return _Checked(
        [_files_check(approved, tried.replied, base, commit)],
        [] if again is None else [_files_call(again, base, commit)],
    )


def _files_call(name: str, base: str, commit: str) -> Returned:
    call = ModuleCall(name=name, ask=ask(base, commit), module=MODULE)
    return Returned(
        Outcome.CALL, "the GitHub module is asked for the files the candidate changed", call=call
    )


def _files_check(approved: Proposed, replied: Replied, base: str, commit: str) -> Result:
    """The files check on the files read. A read that couldn't check is the check's couldn't
    check."""
    read = _files_read(replied, base, commit)
    if read.answer is not Read.THE_ANSWER or read.value is None:
        return _couldnt_read(with_status(read.reason, read.status))
    return touched_files.check_touched_files(approved.version.may_touch, read.value)


def _files_read(replied: Replied, base: str, commit: str) -> GitHubAnswer[frozenset[str]]:
    """The files read in a reply, which only the module itself may give (rule 16)."""
    if not this_round.by_the_module(replied):
        reason = NOT_BY_THE_MODULE.format("the files read")
        return GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason=reason)
    return read_reply(replied.reply.data, base, commit)


def _member_checks(given: Given, commit: str) -> Returned | _Checked:
    """The member's checks check on the latest try's reply, with the next try should it be the
    module's own couldn't check; or the read's first try until a try has a reply."""
    tried = _tries(given, MEMBER_CHECKS)
    if tried.replied is None:
        return _member_checks_call(_first(tried), commit)
    if not this_round.by_the_module(tried.replied):
        reason = NOT_BY_THE_MODULE.format("the member's checks read")
        return _Checked([member_checks.couldnt_check(reason)])
    read = member_checks_call.read_reply(tried.replied.reply.data, commit)
    its_own = read.answer is Answer.COULDNT_CHECK and read.reason in member_checks_call.ITS_OWN
    again = tried.asked_again(its_own)
    return _Checked(
        [member_checks.check_member_checks(read)],
        [] if again is None else [_member_checks_call(again, commit)],
    )


def _member_checks_call(name: str, commit: str) -> Returned:
    call = ModuleCall(name=name, ask=member_checks_call.ask(commit), module=MODULE)
    return Returned(
        Outcome.CALL,
        "the GitHub module is asked how the member's own checks stand on the candidate's commit",
        call=call,
    )


def _checks_untouched(given: Given, base: str, commit: str) -> Returned | _Checked:
    """The rule 34 check on the files read's latest reply and, when it asks for it, the scripts
    read's latest try, with the next try should that be the module's own couldn't check; or the
    scripts read's first try until a try has a reply."""
    files = _tries(given, FILES_READ).replied
    paths = None if files is None else _files_read(files, base, commit)
    if paths is None or paths.answer is not Read.THE_ANSWER or paths.value is None:
        reason = (
            "the files read has no reply"
            if paths is None
            else with_status(paths.reason, paths.status)
        )
        return _Checked([checks_untouched.couldnt_check(reason)])
    if not checks_untouched.asks_for_scripts(paths.value):
        return _Checked([checks_untouched.check_checks_untouched(paths.value, None)])
    tried = _tries(given, SCRIPTS_READ)
    if tried.replied is None:
        return _scripts_call(_first(tried), base, commit)
    if not this_round.by_the_module(tried.replied):
        reason = NOT_BY_THE_MODULE.format("the scripts read")
        scripts = GitHubAnswer(scripts_call.ASKED, Read.COULDNT_CHECK, reason=reason)
    else:
        scripts = scripts_call.read_reply(tried.replied.reply.data, base, commit)
    its_own = scripts.answer is Read.COULDNT_CHECK and scripts.reason == scripts_call.COULDNT_READ
    again = tried.asked_again(its_own)
    return _Checked(
        [checks_untouched.check_checks_untouched(paths.value, scripts)],
        [] if again is None else [_scripts_call(again, base, commit)],
    )


def _scripts_call(name: str, base: str, commit: str) -> Returned:
    call = ModuleCall(name=name, ask=scripts_call.ask(base, commit), module=MODULE)
    return Returned(
        Outcome.CALL,
        "the GitHub module is asked whether the candidate changes the scripts in npm's manifest",
        call=call,
    )


def _dependency_checks(
    given: Given, dependency: Dependency, candidate: Candidate
) -> Returned | _Checked:
    """The two checks of the dependency's move on the latest try's reply, with the next try should
    a side be the module's own couldn't check; or the locked version read's first try until a try
    has a reply. Sides from different tries are never combined."""
    to_read = dependency_move.to_read(dependency, candidate)
    if not isinstance(to_read, dependency_move.LockedRead):
        return _Checked(list(to_read))
    tried = _tries(given, dependency_move.LOCKED_VERSIONS)
    if tried.replied is None:
        return _locked_call(_first(tried), to_read)
    if not this_round.by_the_module(tried.replied):
        return _Checked(
            list(
                dependency_move.couldnt_check(
                    "the reply to the locked version read isn't by the GitHub module itself"
                )
            )
        )
    reads = locked_version_call.read_reply(
        tried.replied.reply.data, to_read.name, to_read.base, to_read.commit
    )
    its_own = any(
        read.answer is Read.COULDNT_CHECK and read.reason == locked_version_call.COULDNT_READ
        for read in reads
    )
    again = tried.asked_again(its_own)
    return _Checked(
        list(dependency_move.checked(dependency, *reads)),
        [] if again is None else [_locked_call(again, to_read)],
    )


def _locked_call(name: str, to_read: dependency_move.LockedRead) -> Returned:
    call = ModuleCall(
        name=name,
        ask=locked_version_call.ask(to_read.name, to_read.base, to_read.commit),
        module=MODULE,
    )
    return Returned(
        Outcome.CALL, "the GitHub module is asked for the dependency's locked versions", call=call
    )


_REBUILT_CHANGE = {
    Compared.THE_SAME: RebuiltChange.THE_SAME,
    Compared.DIFFERENT: RebuiltChange.DIFFERENT,
    Compared.COULDNT_CHECK: RebuiltChange.COULDNT_BE_COMPARED,
}


def _with_the_rebuilt_change(given: Given, candidate: Candidate, judged: Returned) -> Returned:
    """A done line with what the rebuilt change is, or the same-change call while it's asked; any
    other line, or a round with no comparison, as it is."""
    if judged.outcome is not Outcome.DONE:
        return judged
    rebuilt = _rebuilt_change(given, candidate)
    if isinstance(rebuilt, Returned):
        return rebuilt
    if rebuilt is None:
        return judged
    return replace(judged, facts=(*judged.facts, REBUILT_CHANGE.said(rebuilt)))


def _rebuilt_change(given: Given, rebuilt: Candidate) -> Returned | RebuiltChange | None:
    """Whether the rebuilt change is the same as the accepted round's, on the latest try's reply;
    the same-change call's next try, or its first until a try has a reply; or None when this isn't
    a rebuilt round of work someone asked for."""
    place = where_it_stands(given.work, given.entries)
    if place is None or place.door is not Door.SOMEONE_ASKED:
        return None
    if given.round not in place.rebuilt_rounds:
        return None
    rounds = _rounds(given, rebuilt)
    if rounds is None:
        return RebuiltChange.COULDNT_BE_COMPARED
    tried = _tries(given, SAME_CHANGE)
    if tried.replied is None:
        return _same_change_call(_first(tried), rounds)
    if not this_round.by_the_module(tried.replied):
        return RebuiltChange.COULDNT_BE_COMPARED
    compared = same_change_call.read_reply(tried.replied.reply.data, rounds)
    its_own = (
        compared.answer is Compared.COULDNT_CHECK
        and compared.reason == same_change_call.COULDNT_READ
    )
    again = tried.asked_again(its_own)
    if again is not None:
        return _same_change_call(again, rounds)
    return _REBUILT_CHANGE[compared.answer]


def _rounds(given: Given, rebuilt: Candidate) -> Rounds | None:
    """The accepted round's base and commit and the rebuilt round's, or None when either round has
    no commit, no round was accepted by the client, or the comparison refuses the two."""
    matched = accepted_round(given.entries, given.round)
    if matched is None:
        return None
    accepted = round_candidate(given.entries, matched)
    accepted_compared = None if accepted is None else _compared(accepted)
    rebuilt_compared = _compared(rebuilt)
    if accepted_compared is None or rebuilt_compared is None:
        return None
    try:
        return Rounds(*accepted_compared, *rebuilt_compared)
    except ValueError:
        # Two rounds the comparison refuses (one base and commit, or a commit that isn't one)
        # become the couldn't-be-compared fact on Verify's line.
        return None


def _same_change_call(name: str, rounds: Rounds) -> Returned:
    call = ModuleCall(name=name, ask=same_change_call.ask(rounds), module=MODULE)
    return Returned(
        Outcome.CALL,
        "the GitHub module is asked whether the rebuilt change is the same as the accepted one",
        call=call,
    )


def _couldnt_read(reason: str) -> Result:
    def read() -> run_check.Found:
        raise run_check.CouldntCheckError(reason)

    return run_check.run_check(touched_files.CHECK, read)


def _judged(given: Given, checked: _Checked, commit: str | None, why: tuple[str, ...]) -> Returned:
    """A failed check fails the round, whatever else couldn't check (D-110). Otherwise a check that
    couldn't check asks the first read asked again, or raises once none is, with `why`. A done line
    names the commit it checked, when the candidate has one (rule 27)."""
    results = checked.results
    combined = combine(VERIFIED, results)
    if combined.answer is Answer.FAILED:
        return Returned(Outcome.FAILED, _line(results), facts=_why_the_work_ends(results))
    if combined.answer is Answer.COULDNT_CHECK:
        if checked.asked_again:
            return checked.asked_again[0]
        raise CouldntCheckError(given.work, f"{combined.reason} couldn't check", why)
    checked_at = "" if commit is None else f"; {COMMIT_CHECKED}: {commit}"
    return Returned(Outcome.DONE, _line(results) + checked_at)


def _why(read_results: list[Result]) -> tuple[str, ...]:
    """Each read's check that couldn't check, with the read's reason. A read's reason is fixed
    words of SDS's own, never a reply's or GitHub's, so an alert may show it (rule 23)."""
    return tuple(
        f"{result.check}: {result.reason}"
        for result in read_results
        if result.answer is Answer.COULDNT_CHECK
    )


def _why_the_work_ends(results: list[Result]) -> tuple[tuple[str, str], ...]:
    """The proposal is out of date when the base doesn't hold the approved old version (D-124)."""
    moved = any(
        result.check == dependency_move.BASE_HOLDS_OLD and result.answer is Answer.FAILED
        for result in results
    )
    if not moved:
        return ()
    return (WHY_THE_WORK_ENDS.said(WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE),)


def _line(results: list[Result]) -> str:
    """Each check's name, answer, and how many things it examined. Never a reason, a note, or a
    check's own words for what it examined."""
    return "; ".join(f"{result.check}: {result.answer.value}{_count(result)}" for result in results)


def _count(result: Result) -> str:
    """The count `run_check` puts first in `examined`, or nothing when there's none."""
    count = result.examined.split(" ", 1)[0]
    return f" ({count} examined)" if count.isdigit() else ""
