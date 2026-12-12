"""The contract for a stage that gives work out as held (rule 36, D-154): only Watch and report,
naming a reply in this round to a running-commit read placed after the revert's deploy, with the
revert commit, and with nothing else to add. A hold with no revert commit, nothing rolled back
(D-154 addition 3), names instead a reply in this round to a health read that reads failed, for a
round whose candidate holds a statement."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.candidate import Candidate
from sds.modules.health import call as health
from sds.modules.health.answers import HealthAnswer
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
REVERT = "7" * 40
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
MODULE = Actor(ActorKind.MODULE, "module-1")


def call_and_reply(name, module, round=1, replied=True):
    place = {"work": WORK, "stage": Stage.WATCH_AND_REPORT, "round": round, "at": START}
    called = Called(**place, by=INSTANCE, call=ModuleCall(name=name, ask="?", module=module))
    reply = Replied(**place, by=MODULE, call_name=name, reply=Reply(MODULE, "words"))
    return (called, reply) if replied else (called,)


DEPLOY = call_and_reply("the deploy", SECRET_STORE)
REVERT_READ = call_and_reply(READ, RUNNING_COMMIT)


def given(stage=Stage.WATCH_AND_REPORT, round=1, entries=(*DEPLOY, *REVERT_READ)):
    return Given(WORK, stage, round, entries)


def held(read=READ, commit=REVERT, line="the change is held", **more):
    return Returned(Outcome.HELD, line, held=Hold(read, commit), **more)


def test_held_on_the_reverts_read_at_watch_and_report_has_no_problems():
    assert contract_problems(given(), held()) == ()


def test_held_on_a_later_try_or_read_after_the_deploy_has_no_problems():
    later = call_and_reply(f"{READ}, read 2", RUNNING_COMMIT)
    entries = (*DEPLOY, *call_and_reply(READ, RUNNING_COMMIT), *later)
    assert contract_problems(given(entries=entries), held(f"{READ}, read 2")) == ()


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.WATCH_AND_REPORT])
def test_only_watch_and_report_gives_work_out_as_held(stage):
    assert NOT_WATCH_AND_REPORT in contract_problems(given(stage), held())


@pytest.mark.parametrize(
    "entries",
    [
        (),
        DEPLOY,
        (*DEPLOY, *call_and_reply(READ, RUNNING_COMMIT, replied=False)),
        REVERT_READ,
        (*REVERT_READ, *DEPLOY),
        (*DEPLOY, *call_and_reply(READ, "another-module")),
        (*DEPLOY, *call_and_reply("another read", RUNNING_COMMIT)),
        call_and_reply("the deploy", SECRET_STORE, round=2) + call_and_reply(READ, RUNNING_COMMIT),
    ],
    ids=[
        "nothing",
        "the deploy alone",
        "the read with no reply",
        "no deploy",
        "the read before the deploy",
        "a reply from another module",
        "another read's reply",
        "the deploy in another round",
    ],
)
def test_held_names_a_reply_to_the_running_commit_read_after_the_deploy_in_this_round(entries):
    assert contract_problems(given(entries=entries), held()) == (HELD_ON_NO_READ,)


def test_held_on_a_read_from_another_round_is_refused():
    entries = (
        *call_and_reply("the deploy", SECRET_STORE, round=1),
        *call_and_reply(READ, RUNNING_COMMIT, round=1),
    )
    assert contract_problems(given(round=2, entries=entries), held()) == (HELD_ON_NO_READ,)


def test_held_without_its_hold_is_refused():
    returned = Returned(Outcome.HELD, "the change is held")
    assert contract_problems(given(), returned) == (HELD_ON_NO_READ, HELD_NO_COMMIT)


@pytest.mark.parametrize("commit", ["7" * 39, "7" * 41, "A" * 40, ""])
def test_held_names_the_revert_commit_as_40_lowercase_hex(commit):
    assert contract_problems(given(), held(commit=commit)) == (HELD_NO_COMMIT,)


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
    returned = Returned(outcome, "a line", held=Hold(READ, REVERT))
    assert contract_problems(given(), returned) == (HELD_ON_NOT_HELD,)


def test_stuck_with_a_hold_is_refused():
    returned = Returned(Outcome.STUCK, "stuck", stuck_on=READ, held=Hold(READ, REVERT))
    assert STUCK_WITH_MORE in contract_problems(given(Stage.RELEASE), returned)


def test_held_still_needs_a_line():
    assert contract_problems(given(), held(line=" ")) == ("it gave back no line for the record",)


HEALTH = "the health read after the release"
HEALTH_HOST, HEALTH_PATH = "app-a.example.com", "/health"
FAILED = HealthAnswer(Answer.FAILED, reason=health.FAILED_READ)
PASSED = HealthAnswer(Answer.PASSED)
A_STATEMENT = ((ItemKind.SETTING, "PAGE_SIZE"),)


def made(statement=A_STATEMENT, round=1):
    candidate = Candidate(commit="2" * 40, base="1" * 40, statement=statement)
    place = {"work": WORK, "stage": Stage.MAKE, "round": round, "at": START}
    return Made(**place, by=MODULE, candidate=candidate)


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
    entries = (made(), *health_read())
    assert contract_problems(given(entries=entries), held_as_is()) == ()


@pytest.mark.parametrize(
    "entries",
    [
        (made(),),
        (made(), *health_read(PASSED)),
        (made(), *health_read(module=RUNNING_COMMIT)),
        (made(), *health_read()[:1]),
        (made(round=2), *health_read(round=1)),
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
    entries = (made(), *health_read())
    returned = held_as_is("another read")
    assert contract_problems(given(entries=entries), returned) == (HELD_ON_NO_FAILED_HEALTH_READ,)


@pytest.mark.parametrize(
    "entries",
    [health_read(), (made(()), *health_read()), (made(round=2), *health_read())],
    ids=["no candidate", "a candidate with no statement", "a candidate of another round"],
)
def test_held_with_nothing_rolled_back_is_for_a_candidate_with_a_statement(entries):
    assert contract_problems(given(entries=entries), held_as_is()) == (HELD_NO_STATEMENT,)


def test_a_hold_with_a_revert_commit_still_needs_the_reverts_read():
    entries = (made(), *health_read())
    assert contract_problems(given(entries=entries), held(HEALTH)) == (HELD_ON_NO_READ,)
