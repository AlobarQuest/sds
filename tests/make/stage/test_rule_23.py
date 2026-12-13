"""Rule 23 at Make: no line, refusal, or error Make gives holds the dependency's name or versions,
the member's repository, a reply's words, or the install's output. Each of them holds the marker, or
the versions, here."""

import pytest

from sds.make.errors import (
    CouldntCheckError,
    NoMakePartError,
    NotAnUpdateError,
    NotByTheModuleError,
    RestNotBuiltError,
)
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Outcome
from tests.make.stage.conftest import (
    DEPENDENCY,
    FORM_ANSWERS,
    INSTALL,
    MARKER,
    RUN_ANSWERS,
    SPEC_FORM,
    START_ANSWERS,
    START_CALL,
    AtMake,
    approved_version,
    finished,
    form_reply,
    run_reply,
    start_reply,
    try_of,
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
    ],
)
def test_rule_23_no_stuck_line_holds_the_dependency_the_repository_or_a_reply(answer):
    returned = stuck_at(answer).run()
    assert returned.outcome is Outcome.STUCK
    holds_none(returned.line)


def test_rule_23_a_failed_installs_line_holds_none_of_its_output():
    at = AtMake().to_the_install().reply(INSTALL, run_reply(finished(1, output=f"x {MARKER}")))
    holds_none(at.run().line)


@pytest.mark.parametrize("returned_at", ["head", "form", "start", "install"])
def test_rule_23_no_calls_line_holds_the_dependency_or_the_repository(returned_at):
    at = AtMake()
    steps = {"head": lambda: at, "form": at.to_the_spec_form}
    steps |= {"start": at.to_the_start, "install": at.to_the_install}
    holds_none(steps[returned_at]().run().line)


def test_rule_23_the_finished_installs_error_holds_none_of_its_output():
    at = AtMake().to_the_install().reply(INSTALL, run_reply(RUN_ANSWERS["installed"]))
    holds_none(str(at.raised(RestNotBuiltError)))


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
