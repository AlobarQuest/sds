"""Rule 11, the Warden's lift: `Lifted` names the Warden and can't be by any other actor, and the
lift names the Warden the login checker names for the token. A checker that names anyone else
stores nothing."""

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.answers import STORED, Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Lifted
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import KnowsOneToken, Says
from tests.orchestrator.lift.conftest import lifts_of

ANOTHER_WARDEN = Actor(ActorKind.WARDEN, "made-up-another-warden")


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.WARDEN])
def test_rule_11_a_lift_by_anyone_but_the_warden_is_refused(flow, kind):
    with pytest.raises(ValueError, match=f"^Lifted can't be by {kind.value}$"):
        Lifted(
            work=flow.work,
            stage=Stage.WATCH_AND_REPORT,
            round=1,
            by=Actor(kind, "made-up"),
            at=flow.now,
        )


def test_rule_11_the_lift_names_the_warden_the_token_names(flow, lift, token):
    assert lift(by=KnowsOneToken(token, who=ANOTHER_WARDEN)) == STORED
    [lifted] = lifts_of(flow)
    assert lifted.by == ANOTHER_WARDEN


def test_rule_11_a_checker_that_names_the_client_stores_nothing(flow, lift):
    kept = list(flow.record.kept)
    the_client = Actor(ActorKind.PERSON_AT_THE_CLIENT, "made-up")
    answer = lift(by=Says(TokenAnswer(Checked.WHO_IT_IS, actor=the_client)))
    assert answer.taken is Taken.COULDNT_CHECK
    assert flow.record.kept == kept
