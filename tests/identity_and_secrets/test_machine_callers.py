import pytest

from sds.identity_and_secrets.machine_callers import (
    MachineCallers,
    MachineCredential,
    NotAMachineCaller,
)
from sds.identity_and_secrets.values import SecretValue


def test_during_a_change_the_old_and_new_credentials_name_one_actor(
    held, other_held, instance_actor
):
    callers = MachineCallers(
        [
            MachineCredential(held.fingerprint, instance_actor),
            MachineCredential(other_held.fingerprint, instance_actor),
        ]
    )
    assert callers.actor_for(held.reveal()) == instance_actor
    assert callers.actor_for(other_held.reveal()) == instance_actor


def test_an_actor_has_at_most_two_credentials(held, other_held, instance_actor):
    third = SecretValue("made-up-value-for-tests-3")
    with pytest.raises(ValueError, match="old and a new"):
        MachineCallers(
            [
                MachineCredential(value.fingerprint, instance_actor)
                for value in (held, other_held, third)
            ]
        )


def test_a_fingerprint_is_listed_once(held, instance_actor):
    credential = MachineCredential(held.fingerprint, instance_actor)
    with pytest.raises(ValueError, match="listed once"):
        MachineCallers([credential, credential])


def test_a_credential_is_listed_by_fingerprint(held, instance_actor):
    with pytest.raises(ValueError, match="fingerprint"):
        MachineCredential(held.fingerprint.sha256, instance_actor)


def test_every_refusal_says_the_same_thing(held, instance_actor):
    callers = MachineCallers([MachineCredential(held.fingerprint, instance_actor)])
    messages = set()
    for presented in ["made-up-but-not-listed", "", None]:
        with pytest.raises(NotAMachineCaller) as refused:
            callers.actor_for(presented)
        messages.add(str(refused.value))
    assert len(messages) == 1


def test_a_credential_is_matched_in_full(held, instance_actor):
    callers = MachineCallers([MachineCredential(held.fingerprint, instance_actor)])
    with pytest.raises(NotAMachineCaller):
        callers.actor_for(held.reveal()[:-1])


def test_a_credential_that_isnt_valid_unicode_is_refused_like_any_other(held, instance_actor):
    callers = MachineCallers([MachineCredential(held.fingerprint, instance_actor)])
    with pytest.raises(NotAMachineCaller) as refused:
        callers.actor_for("made-up\ud800value")
    assert "made-up" not in str(refused.value)
