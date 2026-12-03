"""Rule 11, a cancel's part: a cancel names the person at the client who made it."""

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.answers import Taken
from sds.orchestrator.cancel_my_work import cancel_my_work
from sds.orchestrator.entries import Cancelled
from sds.orchestrator.stages import Stage
from tests.orchestrator.cancel.conftest import WHO_CANCELLED


class Says:
    """A checker that gives one answer, whatever the token."""

    def __init__(self, answer):
        self.answer = answer

    def check(self, token):
        return self.answer


@pytest.mark.parametrize("by", ["warden", "instance", "module_actor", "model_actor"])
def test_rule_11_only_a_person_at_the_client_cancels(flow, by):
    with pytest.raises(ValueError, match="can't be by"):
        Cancelled(work=flow.work, stage=Stage.MAKE, round=1, by=getattr(flow, by), at=flow.start)


def test_rule_11_a_cancel_names_who_made_it(flow):
    entry = Cancelled(work=flow.work, stage=Stage.MAKE, round=1, by=flow.client, at=flow.start)
    assert entry.by == flow.client


def test_rule_11_the_path_names_the_person_the_login_checker_names(flow, cancel):
    flow.run_to(Stage.MAKE)
    cancel()
    [entry] = flow.of(Cancelled)
    assert entry.by == WHO_CANCELLED


def test_rule_11_a_login_that_isnt_a_person_at_the_client_cancels_nothing(flow, arrival):
    flow.run_to(Stage.MAKE)
    names_the_warden = TokenAnswer(Checked.WHO_IT_IS, actor=WHO_CANCELLED)
    # An answer that names the Warden, which `TokenAnswer` refuses to make.
    object.__setattr__(names_the_warden, "actor", flow.warden)
    answer = cancel_my_work(flow.record, Says(names_the_warden), arrival())
    assert answer.taken is Taken.COULDNT_CHECK
    assert flow.of(Cancelled) == []
