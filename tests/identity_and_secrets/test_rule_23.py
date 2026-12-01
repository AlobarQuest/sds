"""Rule 23, this area's part: a held value never shows, and never goes on a command line.

What reaches the record or a log is the code that writes there; here the value can't be shown by
accident, can be named by fingerprint, and can be scrubbed from text.
"""

import copy
import logging
import pickle

import pytest

from sds.identity_and_secrets.commands import command
from sds.identity_and_secrets.machine_callers import (
    MachineCallers,
    MachineCredential,
    NotAMachineCaller,
)
from sds.identity_and_secrets.store import Read, StoreAnswer
from sds.identity_and_secrets.values import SecretValue, scrub


def shown(held):
    return [
        str(held),
        repr(held),
        f"{held}",
        f"{held!r}",
        f"{held:>40}",
        format(held, "s"),
        str([held]),
        str({"value": held}),
    ]


def test_rule_23_a_held_value_never_shows_as_text(held):
    for text in shown(held):
        assert held.reveal() not in text


def test_rule_23_a_held_value_never_shows_in_a_formatted_log_line(held):
    record = logging.LogRecord(
        "sds", logging.INFO, __file__, 1, "read %s, as %r", (held, held), None
    )
    line = logging.Formatter("%(levelname)s %(message)s").format(record)
    assert held.reveal() not in line
    assert held.fingerprint.sha256 in line


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_rule_23_a_held_value_is_never_pickled(held, protocol):
    with pytest.raises(TypeError, match="never"):
        pickle.dumps(held, protocol=protocol)


@pytest.mark.parametrize("make_a_copy", [copy.copy, copy.deepcopy])
def test_rule_23_a_held_value_is_never_copied_out(held, make_a_copy):
    with pytest.raises(TypeError, match="never"):
        make_a_copy(held)


def test_rule_23_a_held_value_has_no_attributes_to_list(held):
    with pytest.raises(TypeError):
        vars(held)


def test_rule_23_a_held_value_is_not_its_text(held):
    assert held != held.reveal()
    assert held.reveal() != held
    assert held.reveal() not in {held}


def test_rule_23_a_refused_value_isnt_repeated(held):
    padded = f" {held.reveal()} "
    with pytest.raises(ValueError) as refused:
        SecretValue(padded)
    assert held.reveal() not in str(refused.value)


def test_rule_23_scrub_replaces_every_held_value(held, other_held):
    text = f"tried {held.reveal()}, then {other_held.reveal()}, then {held.reveal()}"
    scrubbed = scrub(text, [held, other_held])
    assert held.reveal() not in scrubbed
    assert other_held.reveal() not in scrubbed


def test_rule_23_scrub_replaces_the_longer_value_first(held):
    longer = SecretValue(held.reveal() + "-and-more")
    assert longer.reveal() not in scrub(f"x {longer.reveal()} y", [held, longer])
    assert "-and-more" not in scrub(f"x {longer.reveal()} y", [held, longer])


def test_rule_23_a_store_answer_shows_no_value(held):
    answer = StoreAnswer("database_password", Read.THE_VALUE, value=held)
    assert held.reveal() not in repr(answer)
    assert held.reveal() not in str(answer)


def test_rule_23_a_held_value_is_refused_in_a_commands_arguments(held):
    with pytest.raises(ValueError, match="argument"):
        command(["tool", held], {})


def test_rule_23_a_held_values_text_is_refused_in_a_commands_arguments(held):
    with pytest.raises(ValueError, match="argument") as refused:
        command(["tool", f"--token={held.reveal()}"], {"TOKEN": held})
    assert held.reveal() not in str(refused.value)


def test_rule_23_a_held_value_passes_in_the_environment(held):
    built = command(["tool", "--read-token-from-environment"], {"TOKEN": held})
    assert built.arguments == ("tool", "--read-token-from-environment")
    assert built.environment() == {"TOKEN": held.reveal()}


def test_rule_23_a_command_shows_no_value(held):
    built = command(["tool"], {"TOKEN": held})
    assert held.reveal() not in repr(built)
    assert held.reveal() not in str(built)


def test_rule_23_a_refused_caller_isnt_told_the_credential(held, instance_actor):
    callers = MachineCallers([MachineCredential(held.fingerprint, instance_actor)])
    presented = "made-up-but-not-listed"
    with pytest.raises(NotAMachineCaller) as refused:
        callers.actor_for(presented)
    assert presented not in str(refused.value)
