"""Rule 30 at Make: every reply is from outside SDS, so it's read strictly, by its call's reader,
before it's used. A reply of another shape, or about something Make didn't ask, is couldn't check,
and asked again; a reply not by the module itself is refused (rule 16); and a start's reply is read
at the time its reply was recorded, so a launch that had expired by then is never used."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.make.errors import NotByTheModuleError
from sds.modules.github import head_call
from sds.modules.github.answers import GitHubAnswer, Read
from sds.orchestrator.actors import Actor, ActorKind
from tests.make.stage.conftest import (
    FORM,
    HEAD,
    HEAD_READ,
    INSTALL,
    OTHER_HEAD,
    OTHER_LAUNCH,
    RUN_ANSWERS,
    SPEC_FORM,
    START_CALL,
    STARTED,
    AtMake,
    form_reply,
    head_reply,
    run_reply,
    start_reply,
    try_of,
)
from tests.orchestrator.conftest import START

WARDEN = Actor(ActorKind.WARDEN, "the Warden")
SECOND_TRY = {name: try_of(name, 2) for name in (HEAD_READ, SPEC_FORM, START_CALL, INSTALL)}


def at_the(name):
    at = AtMake()
    to = {
        HEAD_READ: lambda: at,
        SPEC_FORM: at.to_the_spec_form,
        START_CALL: at.to_the_start,
        INSTALL: at.to_the_install,
    }
    return to[name]()


def read_as_couldnt_check(name, data, at=None):
    at = at or at_the(name)
    at.reply(name, data)
    assert at.call().name == SECOND_TRY[name]


UNREAD = ["", "{}", "[]", "not JSON", '{"answer": "the answer"}']


@pytest.mark.parametrize("data", UNREAD)
@pytest.mark.parametrize("name", list(SECOND_TRY))
def test_rule_30_a_reply_of_another_shape_is_couldnt_check(name, data):
    read_as_couldnt_check(name, data)


def test_rule_30_a_head_read_reply_about_a_commit_is_couldnt_check():
    answer = GitHubAnswer(head_call.ASKED, Read.THE_ANSWER, HEAD)
    read_as_couldnt_check(HEAD_READ, head_call.reply(OTHER_HEAD, answer))


def test_rule_30_a_head_read_reply_whose_head_isnt_a_commit_is_couldnt_check():
    read_as_couldnt_check(HEAD_READ, head_reply().replace(HEAD, "main"))


def test_rule_30_a_spec_form_reply_for_another_commit_is_couldnt_check():
    read_as_couldnt_check(SPEC_FORM, form_reply(FORM, head=OTHER_HEAD))


def test_rule_30_a_spec_form_reply_for_another_dependency_is_couldnt_check():
    read_as_couldnt_check(SPEC_FORM, form_reply(FORM, name="another-dependency"))


def test_rule_30_a_start_reply_about_another_launch_number_is_couldnt_check():
    read_as_couldnt_check(START_CALL, start_reply(number=2))


def test_rule_30_a_start_reply_about_another_commit_is_couldnt_check():
    read_as_couldnt_check(START_CALL, start_reply(head=OTHER_HEAD))


def test_rule_30_a_start_reply_is_read_at_the_time_it_was_recorded():
    at = at_the(START_CALL)
    expired = START + timedelta(seconds=1)
    later = expired + timedelta(seconds=1)
    data = start_reply(replace(STARTED, expires_at=expired))
    at.reply(START_CALL, data, at=later)
    assert at.call().name == SECOND_TRY[START_CALL]
    at = at_the(START_CALL).reply(START_CALL, data, at=START)
    assert at.call().name == INSTALL


def test_rule_30_a_run_reply_about_another_launch_is_couldnt_check():
    read_as_couldnt_check(INSTALL, run_reply(RUN_ANSWERS["failed"], launch=OTHER_LAUNCH))


@pytest.mark.parametrize("name", list(SECOND_TRY))
def test_rule_30_a_reply_not_by_the_module_is_refused(name):
    at = at_the(name)
    data = {
        HEAD_READ: head_reply(),
        SPEC_FORM: form_reply(),
        START_CALL: start_reply(),
        INSTALL: run_reply(RUN_ANSWERS["failed"]),
    }
    at.reply(name, data[name], by=WARDEN, stood_in_for="made-up")
    at.raised(NotByTheModuleError)
