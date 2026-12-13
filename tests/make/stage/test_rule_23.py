"""Rule 23 at Make: no line, refusal, or error Make gives holds the dependency's name or versions,
the member's repository, a reply's words, a path the round's write names, or the install's output;
nor does the round's commit's message. Each of them holds the marker, or the versions, here."""

import pytest

from sds.make.errors import (
    CouldntCheckError,
    NoMakePartError,
    NotAnUpdateError,
    NotByTheModuleError,
)
from sds.modules.github import round_write_call
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Outcome
from tests.make.stage.conftest import (
    CLOSE,
    CLOSE_ANSWERS,
    DEPENDENCY,
    FORM_ANSWERS,
    INSTALL,
    LOCK,
    LOCK_ANSWERS,
    MARKER,
    REMOVE,
    REMOVE_ANSWERS,
    RUN_ANSWERS,
    SPEC_FORM,
    START_ANSWERS,
    START_CALL,
    WRITE,
    WRITE_ANSWERS,
    AtMake,
    approved_version,
    close_reply,
    finished,
    form_reply,
    lock_reply,
    remove_reply,
    run_reply,
    start_reply,
    try_of,
    write_reply,
)

HELD = (MARKER, DEPENDENCY.name, DEPENDENCY.old, DEPENDENCY.new)


def holds_none(text):
    assert all(each not in text for each in HELD), text


def stuck_at(answer):
    at = AtMake()
    kind, said = answer.split(": ")
    if kind == "form":
        return at.to_the_spec_form().reply(SPEC_FORM, form_reply(FORM_ANSWERS[said]))
    if kind == "start":
        return at.to_the_start().reply(START_CALL, start_reply(START_ANSWERS[said]))
    if kind == "close":
        return at.to_the_close().reply(CLOSE, close_reply(CLOSE_ANSWERS[said]))
    if kind == "write":
        return at.to_the_write().reply(WRITE, write_reply(WRITE_ANSWERS[said]))
    return at.to_the_install().reply(INSTALL, run_reply(RUN_ANSWERS[said]))


@pytest.mark.parametrize(
    "answer",
    [
        "form: no manifest",
        "form: refused",
        "start: ended",
        "start: refused",
        "run: gone",
        "run: refused",
        "run: failed",
        "run: timed out",
        "close: gone",
        "close: refused",
        "write: gone",
        "write: refused",
        "write: refused by GitHub",
        "write: unwritable",
    ],
)
def test_rule_23_no_stuck_line_holds_the_dependency_the_repository_or_a_reply(answer):
    returned = stuck_at(answer).run()
    assert returned.outcome is Outcome.STUCK
    holds_none(returned.line)


def test_rule_23_a_failed_installs_line_holds_none_of_its_output():
    at = AtMake().to_the_install().reply(INSTALL, run_reply(finished(1, output=f"x {MARKER}")))
    holds_none(at.run().line)


@pytest.mark.parametrize(
    "returned_at",
    ["head", "form", "start", "install", "close", "write", "made", "remove", "lock"]
    + ["nothing removed"],
)
def test_rule_23_no_calls_line_holds_the_dependency_or_the_repository(returned_at):
    at = AtMake()
    steps = {"head": lambda: at, "form": at.to_the_spec_form}
    steps |= {"start": at.to_the_start, "install": at.to_the_install}
    steps |= {"close": at.to_the_close, "write": at.to_the_write, "remove": at.made}
    steps |= {"lock": at.nothing_to_write, "nothing removed": at.already_there}
    steps["made"] = lambda: at.to_the_write().reply(WRITE, write_reply())
    holds_none(steps[returned_at]().run().line)


def test_rule_23_the_commits_message_holds_none_of_them():
    holds_none(round_write_call.asked(AtMake().to_the_write().call().ask).message)


@pytest.mark.parametrize("answer", ["removed", "already gone", "refused"])
def test_rule_23_the_done_line_holds_none_of_them(answer):
    at = AtMake().made().reply(REMOVE, remove_reply(REMOVE_ANSWERS[answer]))
    holds_none(at.run().line)


def test_rule_23_a_launch_left_after_couldnt_check_says_none_of_the_replies():
    at = AtMake().made()
    for number in (1, 2, 3):
        at.reply(try_of(REMOVE, number), remove_reply(REMOVE_ANSWERS["couldn't check"]))
    returned = at.run()
    assert returned.left is not None
    holds_none(returned.line)
    holds_none(returned.left.value)


@pytest.mark.parametrize("answer", ["removed", "refused"])
def test_rule_23_an_install_that_changed_nothing_says_none_of_them(answer):
    at = AtMake().already_there().reply(REMOVE, remove_reply(REMOVE_ANSWERS[answer]))
    returned = at.run()
    assert returned.outcome is Outcome.NOTHING_NEEDED
    holds_none(returned.line)
    for name, value in returned.facts:
        holds_none(name)
        holds_none(value)


@pytest.mark.parametrize("answer", ["not there", "another version", "a v prefix", "a build part"])
def test_rule_23_a_lock_that_doesnt_hold_the_approved_version_says_none_of_them(answer):
    at = AtMake().nothing_to_write().lock(lock_reply(LOCK_ANSWERS[answer]))
    returned = at.run()
    assert returned.outcome is Outcome.STUCK
    holds_none(returned.line)
    assert returned.facts == ()


def test_rule_23_the_lock_reads_last_error_holds_none_of_the_reply():
    at = AtMake().nothing_to_write()
    for number in (1, 2, 3):
        at.lock(lock_reply(LOCK_ANSWERS["couldn't check"]), name=try_of(LOCK, number))
    holds_none(str(at.raised(CouldntCheckError)))


def test_rule_23_the_last_tries_error_holds_none_of_the_reply():
    at = AtMake().to_the_install()
    for number in (1, 2, 3):
        at.reply(try_of(INSTALL, number), f"unread {MARKER}")
    holds_none(str(at.raised(CouldntCheckError)))


def test_rule_23_a_refusal_holds_none_of_what_it_refused():
    holds_none(str(AtMake(version=None).raised(NotAnUpdateError)))
    holds_none(str(AtMake(version=approved_version(None)).raised(NotAnUpdateError)))
    holds_none(str(AtMake(part=None).raised(NoMakePartError)))


def test_rule_23_a_reply_not_by_the_module_is_refused_in_words_that_hold_none_of_it():
    person = Actor(ActorKind.WARDEN, "the Warden")
    at = AtMake().to_the_start()
    at.reply(START_CALL, start_reply(), by=person, stood_in_for="secret-store")
    holds_none(str(at.raised(NotByTheModuleError)))
