"""Rule 12: an instance rotates only its own client's secrets. An ask that names another client is
refused before anything else is looked at, and so is a show."""

import pytest

from sds.instance.rotate_secret import REFUSED
from sds.intake.answers import ANOTHER_CLIENT
from sds.orchestrator.stop import Switch

ANOTHER = "another-made-up-client"


@pytest.mark.parametrize("switch", [Switch.CLEAR, Switch.STOPPED])
def test_rule_12_an_ask_for_another_client_is_refused_and_starts_nothing(parts, ask, switch):
    parts.stop.switch = switch

    done = ask(client=ANOTHER)

    assert (done.code, done.line["reason"]) == (REFUSED, ANOTHER_CLIENT)
    assert parts.record.kept == [] and ANOTHER not in done.said


def test_rule_12_another_clients_rotation_isnt_shown(ask, show):
    work = ask().shown.work
    done = show(work, client=ANOTHER)
    assert (done.code, done.shown, done.line["reason"]) == (REFUSED, None, ANOTHER_CLIENT)
