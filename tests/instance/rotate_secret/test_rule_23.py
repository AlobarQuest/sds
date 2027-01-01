"""Rule 23: a secret never appears in the record or a log. A value given anywhere on the command
line is refused, and what the command says repeats none of it. No line holds a secret's ID."""

import pytest

from sds.instance.rotate_secret import REFUSED
from sds.orchestrator.stages import Stage
from sds.record.secret_samples import SECRET_SAMPLES
from tests.identity_and_secrets.rotation.conftest import NEW, OLD
from tests.instance.rotate_secret.conftest import ASK

SHAPED = SECRET_SAMPLES[1][1]
VALUE = "a-made-up-value-of-no-shape"


@pytest.mark.parametrize(
    "given", [{"client": VALUE}, {"secret": VALUE}, {"ask": VALUE}, {"by": SHAPED}]
)
def test_rule_23_a_value_in_a_names_place_is_refused_and_not_repeated(parts, ask, given):
    done = ask(**given)

    assert (done.code, parts.record.kept) == (REFUSED, [])
    assert not any(each in done.said for each in given.values())


@pytest.mark.parametrize(
    ("what", "given"),
    [
        (VALUE, []),
        ("ask", [VALUE]),
        ("ask", ["--secret", VALUE]),
        ("ask", ["--client", VALUE, "--secret", VALUE, "--ask", ASK, "--by", VALUE, f"--{VALUE}"]),
        ("show", [f"--{VALUE}"]),
        ("show", ["--works", VALUE]),
    ],
)
def test_rule_23_a_value_given_anywhere_isnt_repeated(command, what, given):
    done = command(what, *given)
    assert done.code == REFUSED and VALUE not in done.said


def test_rule_23_no_line_holds_a_value_or_a_secrets_id(flow, ask, show):
    flow.work = ask().shown.work
    said = ""
    for stage in (Stage.RELEASE, Stage.WATCH_AND_REPORT):
        flow.run_to(stage)
        said += show(flow.work).said
    ids = list(flow.world.vault.temporaries)
    assert ids
    flow.run()
    said += show(flow.work).said

    assert not any(each in said for each in (*ids, OLD.reveal(), NEW.reveal()))
