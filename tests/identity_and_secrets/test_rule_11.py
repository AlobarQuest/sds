"""Rule 11, this area's part: the record names who acted.

A machine caller is named as the one actor its credential stands for. An unknown credential, an
empty one, or one that names no actor gives no actor at all.

The login token's part: who it is names a person at the client, by the instance's one login.
Refused and couldn't check name no one, so nothing can be recorded as anyone's from them.
"""

import pytest

from sds.identity_and_secrets.login_tokens import Checked
from sds.identity_and_secrets.machine_callers import (
    MachineCallers,
    MachineCredential,
    NotAMachineCaller,
)
from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.values import fingerprint_of
from sds.orchestrator.actors import Actor, ActorKind
from tests.identity_and_secrets.conftest import LOGIN


def test_rule_11_a_known_credential_names_its_actor(held, other_held, instance_actor, module_actor):
    callers = MachineCallers(
        [
            MachineCredential(held.fingerprint, instance_actor),
            MachineCredential(other_held.fingerprint, module_actor),
        ]
    )
    assert callers.actor_for(held.reveal()) == instance_actor
    assert callers.actor_for(other_held.reveal()) == module_actor


@pytest.mark.parametrize("presented", ["made-up-but-not-listed", "", "   ", None, b"bytes", 1])
def test_rule_11_an_unknown_or_empty_credential_gives_no_actor(held, instance_actor, presented):
    callers = MachineCallers([MachineCredential(held.fingerprint, instance_actor)])
    with pytest.raises(NotAMachineCaller):
        callers.actor_for(presented)


def test_rule_11_no_list_gives_no_actor(held):
    with pytest.raises(NotAMachineCaller):
        MachineCallers([]).actor_for(held.reveal())


@pytest.mark.parametrize("actor", [None, "instance-a", ""])
def test_rule_11_a_credential_that_names_no_actor_is_refused(held, actor):
    with pytest.raises(ValueError, match="actor"):
        MachineCredential(held.fingerprint, actor)


def test_rule_11_a_fingerprint_that_names_two_actors_is_refused(held, instance_actor, module_actor):
    with pytest.raises(ValueError, match="one actor"):
        MachineCallers(
            [
                MachineCredential(held.fingerprint, instance_actor),
                MachineCredential(fingerprint_of(held.reveal()), module_actor),
            ]
        )


def test_rule_11_who_it_is_names_a_person_at_the_client_by_the_login(checker, login_service):
    answer = checker.check(login_service.token())
    assert answer.actor == Actor(ActorKind.PERSON_AT_THE_CLIENT, LOGIN)


def test_rule_11_a_refusal_names_no_one(checker, login_service):
    answer = checker.check(login_service.token(login_service.claims(aud="another-client")))
    assert answer.answer is Checked.REFUSED
    assert answer.actor is None


def test_rule_11_couldnt_check_names_no_one(checker, login_service, keys_sender):
    keys_sender.reply = Reply(500, b"")
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.COULDNT_CHECK
    assert answer.actor is None
