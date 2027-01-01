"""Rule 11, at the door for a secret to rotate: the record names who acted. The Warden's ask is by
the Warden, by name, and a fact is by the module that reported it, so neither is taken from anyone
else."""

import pytest

from sds.intake.answers import Refusal, Taken
from sds.intake.rotation import NOT_BY_THE_WARDEN
from sds.intake.wardens_ask import NO_NAME
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import SecretToRotate, WhyRotate
from tests.intake.rotation.conftest import EACH_REASON, NOW, WARDEN

PAIRS = [(why, by) for why in WhyRotate for by in ActorKind]


@pytest.mark.parametrize(("why", "by"), PAIRS)
def test_rule_11_each_reason_is_taken_only_from_who_gives_it(flow, send, why, by):
    asked = NOW if why is WhyRotate.THE_WARDEN_ASKED else None
    answer = send(why, by, asked)

    if by is EACH_REASON[why]:
        assert answer.taken is Taken.STORED
        return
    assert (answer.taken, flow.record.kept) == (Taken.REFUSED, [])
    if why is WhyRotate.THE_WARDEN_ASKED:
        assert NOT_BY_THE_WARDEN in answer.reason
    else:
        assert answer.refusal is Refusal.NOT_BY_A_MODULE


def test_rule_11_the_wardens_ask_names_the_warden_who_asked_and_when(flow, ask):
    ask()

    [entry] = flow.record.kept
    assert type(entry) is SecretToRotate and entry.why is WhyRotate.THE_WARDEN_ASKED
    assert entry.by == Actor(ActorKind.WARDEN, WARDEN) and entry.at == NOW
    assert NOW.isoformat() in entry.fact


def test_rule_11_an_ask_that_names_no_warden_is_refused(flow, ask):
    answer = ask(by=" ")

    assert (answer.taken, flow.record.kept) == (Taken.REFUSED, []) and NO_NAME in answer.reason
