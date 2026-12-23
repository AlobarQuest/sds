"""The contract for a stage that gives work out as held (rule 36, D-154): only Watch and report,
naming a running-commit read in this round whose reply reports the commit before the round's merge,
with that commit, and with nothing else to add. The read may come with no deploy, since the app may
be back already. A hold with no commit, nothing rolled back
(D-154 addition 3), names instead a reply in this round to a health read that reads failed, for a
round whose candidate holds a statement."""

import pytest

from sds.checks.result import Answer
from sds.make.candidate import Candidate
from sds.modules.health import call as health
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit import call as running_commit
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.modules.running_commit.call import MODULE as RUNNING_COMMIT
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Made, Outcome, Replied
from sds.orchestrator.stage_contract import (
    HELD_NO_COMMIT,
    HELD_NO_STATEMENT,
    HELD_ON_NO_FAILED_HEALTH_READ,
    HELD_ON_NO_READ,
    HELD_ON_NOT_HELD,
    HELD_WITH_MORE,
    NOT_WATCH_AND_REPORT,
    STUCK_WITH_MORE,
    Given,
    Hold,
    Returned,
    contract_problems,
)
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from tests.orchestrator.conftest import START

WORK = "work-1"
READ = "the read after the deploy"
MERGED, BEFORE, OTHER = "2" * 40, "1" * 40, "7" * 40
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
MODULE = Actor(ActorKind.MODULE, "module-1")


def read(name=READ, commit=BEFORE, round=1, module=RUNNING_COMMIT, replied=True):
    """A read of the commit the app runs, whose reply reports `commit`."""
    place = {"work": WORK, "stage": Stage.WATCH_AND_REPORT, "round": round, "at": START}
    ask = running_commit.ask("app-a.example.com", "/version")
    called = Called(**place, by=INSTANCE, call=ModuleCall(name=name, ask=ask, module=module))
    answer = RunningCommitAnswer(Report.REPORTED, commit=commit)
    data = running_commit.reply("app-a.example.com", "/version", answer)
    reply = Replied(**place, by=MODULE, call_name=name, reply=Reply(MODULE, data))
    return (called, reply) if replied else (called,)


def made(statement=(), round=1):
    candidate = Candidate(commit=MERGED, base=BEFORE, statement=statement)
    place = {"work": WORK, "stage": Stage.MAKE, "round": round, "at": START}
    return Made(**place, by=MODULE, candidate=candidate)


def given(stage=Stage.WATCH_AND_REPORT, round=1, entries=None):
    return Given(WORK, stage, round, (made(), *read()) if entries is None else entries)


def held(read=READ, commit=BEFORE, line="the change is held", **more):
    return Returned(Outcome.HELD, line, held=Hold(read, commit), **more)


def test_held_on_the_read_that_reports_the_commit_before_the_merge_has_no_problems():
    assert contract_problems(given(), held()) == ()


def test_held_on_a_later_read_has_no_problems():
    later = f"{READ}, read 2"
    entries = (made(), *read(commit=MERGED), *read(later))
    assert contract_problems(given(entries=entries), held(later)) == ()


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.WATCH_AND_REPORT])
def test_only_watch_and_report_gives_work_out_as_held(stage):
    assert NOT_WATCH_AND_REPORT in contract_problems(given(stage), held())


@pytest.mark.parametrize(
    "entries",
    [
        (made(),),
        (made(), *read(replied=False)),
        (made(), *read(module="another-module")),
        (made(), *read("another read")),
        (made(), *read(commit=MERGED)),
        (made(), *read(round=2)),
    ],
    ids=[
        "nothing",
        "the read with no reply",
        "a reply from another module",
        "another read's reply",
        "a reply that reports the merged commit",
        "the read in another round",
    ],
)
def test_held_names_a_read_in_this_round_that_reports_the_commit(entries):
    assert contract_problems(given(entries=entries), held()) == (HELD_ON_NO_READ,)


def test_held_without_its_hold_is_refused():
    returned = Returned(Outcome.HELD, "the change is held")
    assert contract_problems(given(), returned) == (HELD_ON_NO_READ, HELD_NO_COMMIT)


def test_held_on_a_commit_that_isnt_the_one_before_the_merge_is_refused():
    entries = (made(), *read(commit=OTHER))
    assert contract_problems(given(entries=entries), held(commit=OTHER)) == (HELD_NO_COMMIT,)


@pytest.mark.parametrize(
    "more",
    [
        {"call": ModuleCall(name="another", ask="asks", module="module-1")},
        {"names": ("member-1",)},
        {"facts": (("door", "someone asked"),)},
        {"stuck_on": READ},
    ],
    ids=["a call", "names", "facts", "a reply it's stuck on"],
)
def test_held_adds_nothing_else(more):
    assert contract_problems(given(), held(**more)) == (HELD_WITH_MORE,)


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED, Outcome.FAILED])
def test_a_hold_comes_only_with_held(outcome):
    returned = Returned(outcome, "a line", held=Hold(READ, BEFORE))
    assert contract_problems(given(), returned) == (HELD_ON_NOT_HELD,)


def test_stuck_with_a_hold_is_refused():
    returned = Returned(Outcome.STUCK, "stuck", stuck_on=READ, held=Hold(READ, BEFORE))
    assert STUCK_WITH_MORE in contract_problems(given(Stage.RELEASE), returned)


def test_held_still_needs_a_line():
    assert contract_problems(given(), held(line=" ")) == ("it gave back no line for the record",)


HEALTH = "the health read after the release"
HEALTH_HOST, HEALTH_PATH = "app-a.example.com", "/health"
FAILED = HealthAnswer(Answer.FAILED, reason=health.FAILED_READ)
PASSED = HealthAnswer(Answer.PASSED)
A_STATEMENT = ((ItemKind.SETTING, "PAGE_SIZE"),)


def health_read(answer=FAILED, round=1, module=health.MODULE):
    place = {"work": WORK, "stage": Stage.WATCH_AND_REPORT, "round": round, "at": START}
    ask = health.ask(HEALTH_HOST, HEALTH_PATH)
    called = Called(**place, by=INSTANCE, call=ModuleCall(name=HEALTH, ask=ask, module=module))
    data = health.reply(HEALTH_HOST, HEALTH_PATH, answer)
    reply = Replied(**place, by=MODULE, call_name=HEALTH, reply=Reply(MODULE, data))
    return (called, reply)


def held_as_is(read=HEALTH):
    return Returned(Outcome.HELD, "the change is held", held=Hold(read, None))


def test_held_with_nothing_rolled_back_on_a_failed_health_read_has_no_problems():
    entries = (made(A_STATEMENT), *health_read())
    assert contract_problems(given(entries=entries), held_as_is()) == ()


@pytest.mark.parametrize(
    "entries",
    [
        (made(A_STATEMENT),),
        (made(A_STATEMENT), *health_read(PASSED)),
        (made(A_STATEMENT), *health_read(module=RUNNING_COMMIT)),
        (made(A_STATEMENT), *health_read()[:1]),
        (made(A_STATEMENT, round=2), *health_read(round=1)),
    ],
    ids=[
        "no health read",
        "a passed health read",
        "another module's read",
        "no reply",
        "a read from another round",
    ],
)
def test_held_with_nothing_rolled_back_names_a_failed_health_read_in_this_round(entries):
    round = 2 if entries[0].round == 2 else 1
    problems = contract_problems(given(round=round, entries=entries), held_as_is())
    assert HELD_ON_NO_FAILED_HEALTH_READ in problems


def test_held_with_nothing_rolled_back_on_another_reply_is_refused():
    entries = (made(A_STATEMENT), *health_read())
    returned = held_as_is("another read")
    assert contract_problems(given(entries=entries), returned) == (HELD_ON_NO_FAILED_HEALTH_READ,)


@pytest.mark.parametrize(
    "entries",
    [health_read(), (made(), *health_read()), (made(A_STATEMENT, round=2), *health_read())],
    ids=["no candidate", "a candidate with no statement", "a candidate of another round"],
)
def test_held_with_nothing_rolled_back_is_for_a_candidate_with_a_statement(entries):
    assert contract_problems(given(entries=entries), held_as_is()) == (HELD_NO_STATEMENT,)


def test_a_hold_with_a_commit_still_needs_the_read_that_reports_it():
    entries = (made(A_STATEMENT), *health_read())
    assert contract_problems(given(entries=entries), held(HEALTH)) == (HELD_ON_NO_READ,)
