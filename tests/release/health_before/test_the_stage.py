"""Release's health read before the merge, for an app that deploys: the first step after the checks
pass gives the health call, never the write. Passed and failed each go on to the write; couldn't
check is asked again, and after its last try raises by name. The read is asked once a naming: a
write asked again doesn't repeat it, and after the Warden's retry it's asked again before the
renamed write. An app that doesn't deploy gives the write first, as before."""

import pytest

from sds.modules.github import put_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.write_answers import Put, PutAnswer, Why
from sds.modules.health import call as health
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES
from sds.release.calls import ActedOnError, CouldntCheckError, NotByTheModuleError
from sds.release.health_before import HEALTH, HEALTH_TRIES_USED
from sds.release.stage import PUT
from tests.release.conftest import BASE, CLIENT, COMMIT, MEMBER, WORK, AtRelease
from tests.release.health_before.conftest import (
    COULDNT,
    FAILED,
    HOST,
    PASSED,
    Before,
    health_call,
    health_reply,
    retried,
    tried,
)

COULDNT_WRITE = PutAnswer("made-up", Put.COULDNT_CHECK, reason="made-up")
GITHUBS_OWN = PutAnswer("made-up", Put.REFUSED, why=Why.GITHUB, reason=Why.GITHUB.value)


def test_the_first_step_gives_the_health_call_and_never_the_write():
    returned = Before().run()
    assert returned.outcome is Outcome.CALL
    assert isinstance(returned.call, ModuleCall)
    assert (returned.call.name, returned.call.module) == (HEALTH, health.MODULE)
    assert (returned.call.may_act_on, returned.call.may_delete) == ((), ())


@pytest.mark.parametrize("answer", [PASSED, FAILED], ids=["passed", "failed"])
def test_after_a_passed_or_a_failed_read_the_next_step_gives_the_write(answer):
    returned = Before().health(answer).run()
    assert returned.outcome is Outcome.CALL
    assert isinstance(returned.call, ModuleCall)
    assert (returned.call.name, returned.call.module) == (PUT, GITHUB)
    assert (returned.call.may_act_on, returned.call.may_delete) == ((MEMBER,), ())


def test_a_failed_read_adds_no_line_and_no_fact():
    returned = Before().health(FAILED).run()
    assert (returned.names, returned.facts, returned.stuck_on) == ((), (), None)
    assert returned.line == Before().health(PASSED).run().line


def test_a_couldnt_check_is_asked_again_under_the_next_tries_name():
    returned = Before().health(COULDNT).run()
    assert isinstance(returned.call, ModuleCall)
    assert returned.call.name == tried(HEALTH, 2)
    assert returned.call.ask == health_call().ask


def test_after_the_last_tries_couldnt_check_it_raises_with_this_reads_names():
    before = Before()
    for number in range(1, TRIES + 1):
        before.health(COULDNT, name=tried(HEALTH, number))
    with pytest.raises(CouldntCheckError) as raised:
        before.run()
    assert str(raised.value) == (
        f"{WORK}: Release couldn't check the health read before the merge's reply, because "
        f"{HEALTH_TRIES_USED}"
    )
    assert str(TRIES) in HEALTH_TRIES_USED


def test_a_persons_reply_raises_as_the_other_calls_do():
    before = Before().call(health_call(), health_reply(by=CLIENT), stood_in_for=health.MODULE)
    with pytest.raises(NotByTheModuleError, match="health read before the merge"):
        before.run()


def test_a_reply_that_cant_be_read_raises_as_the_other_calls_do():
    before = Before().call(health_call(), health_reply(host=f"other.{HOST}"))
    with pytest.raises(CouldntCheckError) as raised:
        before.run()
    assert str(raised.value).endswith(health.NOT_ASKED)


def test_a_reply_that_acted_on_anything_raises_as_the_other_calls_do():
    before = Before().call(health_call(), health_reply(acted_on=(MEMBER,)))
    with pytest.raises(ActedOnError, match="health read before the merge"):
        before.run()


def test_a_write_asked_again_after_its_couldnt_check_doesnt_repeat_the_read():
    returned = Before().health().write(COULDNT_WRITE).run()
    assert isinstance(returned.call, ModuleCall)
    assert (returned.call.name, returned.call.module) == (tried(PUT, 2), GITHUB)


def test_after_the_wardens_retry_the_read_is_asked_again_before_the_renamed_write():
    before = Before().health().write(GITHUBS_OWN).retry(PUT)
    returned = before.run()
    assert isinstance(returned.call, ModuleCall)
    assert (returned.call.name, returned.call.module) == (retried(HEALTH, 1), health.MODULE)
    returned = before.health(name=retried(HEALTH, 1)).run()
    assert isinstance(returned.call, ModuleCall)
    assert returned.call.name == retried(PUT, 1)


def test_an_app_that_doesnt_deploy_gives_the_write_first_as_before():
    returned = AtRelease().run()
    assert isinstance(returned.call, ModuleCall)
    assert (returned.call.name, returned.call.module) == (PUT, GITHUB)
    assert put_call.asked(returned.call.ask) == (COMMIT, BASE)
