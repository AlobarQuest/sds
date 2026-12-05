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

Then the statement check and the kind check run. A statement with nothing in it and work with no
kind each add no answer, and neither is ever passed. Any check failed gives a failed line, so the
round fails (D-110). When the base check is one that failed, whatever the others answered, that
line also says, as a fact, that the proposal is out of date, and the work ends there (D-124). A
base check that passed or couldn't check says no such fact. Otherwise any check that couldn't check
asks a read again, or raises an error by name. A read is asked again when its latest reply is the
module's own couldn't check and a try is left: the files read first, then the locked version read,
each try with the same ask. A reply a person gave, one that can't be read, and one about another
name, base, or commit are never asked again. Otherwise the stage raises, with no line, so the work
stays at Verify until its time limit raises it (rule 21). Otherwise the line says done. What
follows a line is the conveyor's, acceptance too.

Each line and error names checks, their answers, and how many things each examined, and nothing a
check found: no path, no statement item, no check's own words, and no reply's reason (rule 23).
"""

from dataclasses import dataclass, field
from typing import ClassVar, Final

from sds.checks import run_check
from sds.checks.result import Answer, Result, combine
from sds.make.candidate import Candidate
from sds.modules.github import locked_version_call
from sds.modules.github.answers import Read
from sds.modules.github.files_changed_call import COULDNT_READ, MODULE, ask, read_reply
from sds.orchestrator import this_round
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome, Proposed, Replied
from sds.orchestrator.kind_of_work import WHY_THE_WORK_ENDS, WhyTheWorkEnds
from sds.orchestrator.place import proposed_here
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import MakesLineError as MakesLineError
from sds.propose.dependency import Dependency
from sds.verify import dependency_move, touched_files
from sds.verify.kind_check import KindChecks, check_kind
from sds.verify.statement import check_statement

FILES_READ: Final = "the files the candidate changed"
VERIFIED: Final = "what was made is what was approved"
# Propose's round. Rounds after a failure start again at Make, so the approved version is here.
PROPOSED_IN: Final = 1


class CouldntCheckError(Exception):
    """A check, or a fact the stage needs, couldn't be read. The message says which."""

    def __init__(self, work: str, what: str) -> None:
        super().__init__(f"{work}: Verify couldn't check, because {what}")


@dataclass(frozen=True, kw_only=True)
class VerifyStage:
    """`kind_checks` are the declared kinds of change and the check declared for each."""

    stage: ClassVar[Stage] = Stage.VERIFY
    kind_checks: KindChecks

    def run(self, given: Given) -> Returned:
        approved = _approved(given)
        candidate = this_round.candidate(given)
        if candidate is None:
            return Returned(
                Outcome.NOTHING_NEEDED,
                f"Make made nothing in round {given.round}, so nothing was checked",
            )
        checked = _Checked()
        compared = _compared(candidate)
        if compared is not None:
            files = _files(given, approved, *compared)
            if isinstance(files, Returned):
                return files
            checked.add(files)
        version = approved.version
        if version.dependency is not None:
            moved = _dependency_checks(given, version.dependency, candidate)
            if isinstance(moved, Returned):
                return moved
            checked.add(moved)
        for answer in (
            check_statement(version.may_touch, candidate),
            check_kind(version, candidate, self.kind_checks),
        ):
            if isinstance(answer, Result):
                checked.results.append(answer)
        return _judged(given, checked)


@dataclass
class _Checked:
    """Each check's result, and the reads asked again, in order, should the checks couldn't
    check."""

    results: list[Result] = field(default_factory=list)
    asked_again: list[Returned] = field(default_factory=list)

    def add(self, other: "_Checked") -> None:
        self.results.extend(other.results)
        self.asked_again.extend(other.asked_again)


def _approved(given: Given) -> Proposed:
    stored = proposed_here(given.entries, Stage.PROPOSE, PROPOSED_IN)
    if stored is None:
        raise CouldntCheckError(given.work, f"no proposal version of round {PROPOSED_IN} is stored")
    return stored


def _compared(candidate: Candidate) -> tuple[str, str] | None:
    """The base and commit the files read compares, when the candidate has a commit."""
    if candidate.base is None or candidate.commit is None:
        return None
    return candidate.base, candidate.commit


def _files(given: Given, approved: Proposed, base: str, commit: str) -> Returned | _Checked:
    """The files check on the latest try's reply, with the next try should it couldn't check; or
    the files read's first try until a try has a reply."""
    tried = this_round.tries(given, FILES_READ)
    if tried.replied is None:
        return _files_call(FILES_READ, base, commit)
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
    if not this_round.by_the_module(replied):
        return _couldnt_read("the reply to the files read isn't by the GitHub module itself")
    read = read_reply(replied.reply.data, base, commit)
    if read.answer is not Read.THE_ANSWER or read.value is None:
        return _couldnt_read(read.reason)
    return touched_files.check_touched_files(approved.version.may_touch, read.value)


def _dependency_checks(
    given: Given, dependency: Dependency, candidate: Candidate
) -> Returned | _Checked:
    """The two checks of the dependency's move on the latest try's reply, with the next try should
    a side be the module's own couldn't check; or the locked version read's first try until a try
    has a reply. Sides from different tries are never combined."""
    to_read = dependency_move.to_read(dependency, candidate)
    if not isinstance(to_read, dependency_move.LockedRead):
        return _Checked(list(to_read))
    tried = this_round.tries(given, dependency_move.LOCKED_VERSIONS)
    if tried.replied is None:
        return _locked_call(dependency_move.LOCKED_VERSIONS, to_read)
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


def _couldnt_read(reason: str) -> Result:
    def read() -> run_check.Found:
        raise run_check.CouldntCheckError(reason)

    return run_check.run_check(touched_files.CHECK, read)


def _judged(given: Given, checked: _Checked) -> Returned:
    """A failed check fails the round, whatever else couldn't check (D-110). Otherwise a check that
    couldn't check asks the first read asked again, or raises once none is."""
    results = checked.results
    combined = combine(VERIFIED, results)
    if combined.answer is Answer.FAILED:
        return Returned(Outcome.FAILED, _line(results), facts=_why_the_work_ends(results))
    if combined.answer is Answer.COULDNT_CHECK:
        if checked.asked_again:
            return checked.asked_again[0]
        raise CouldntCheckError(given.work, f"{combined.reason} couldn't check")
    return Returned(Outcome.DONE, _line(results))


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
